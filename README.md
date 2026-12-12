# Colab Render Bridge

把一次有明确边界的渲染交给本地 Blender 或 Google Colab，返回 PNG 和可核对的执行回执。项目既能直接从命令行运行，也可作为本地 MCP 工具。它是用户上传的 Colab Render Pool MVP 的**收敛版**，不是原包镜像。

## 需求和取舍

- **长期可调用**：常驻的是客户端的 MCP 注册和可撤销的 Google 授权，不是 GPU 虚拟机。需要时申请，完成后下载并释放。不读 Edge 配置、Cookie、浏览器会话或旧 Colab 明文 token。
- **运行时无浏览器**：首次 Google OAuth 同意可在已登录的 Edge 里完成；授权仍需本人在 Google 页面批准，授权码只填回 Google 官方终端提示，不进聊天、代码或 GitHub。之后同一执行主机使用官方 CLI 保存的凭证；吊销、过期或需重新确认时必须重新授权。
- **跨客户端**：本地 MCP stdio 给支持 MCP 的 Codex、Claude Code、Gemini CLI、Cursor 等。同一 Python 入口也能供不支持 MCP、但能运行命令的工具调用。仅聊天、不能调用工具的模型无法直接用。不会把工具“永久写进模型”。
- **V0.1 验收**：固定的 Blender 场景，可选尺寸、旋转和调色板；一张 PNG、尺寸、体积、SHA-256 和任务状态。默认本地 CPU。Colab 为显式启用的可选后端；不带任意脚本、任意路径、外部下载输入、长驻进程、通用 Blender 文件导入或原 MVP 未验证的 CU 路由。

## 本地验证（Linux / macOS；Windows 用 WSL）

需要 Python 3.10+ 与可执行的 Blender（实际验证环境：Linux、Blender 4.3.2）。从项目目录运行：

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tests/live_local_mcp.py
.venv/bin/python bridge.py --size 256 --angle 25 --palette jade
```

默认输出目录为 `~/.colab-render-bridge`，可由宿主通过 `RENDER_OUTPUT_DIR` 指定。产物文件和 JSON 回执可按 ID 对照。目录应只对单一受信用户开放；同一个目录共用单任务锁，不是跨机器的全局额度控制。

## Colab：在运行 MCP 的同一个宿主授权

官方 [Google Colab CLI](https://github.com/googlecolab/google-colab-cli) 支持 Linux/macOS。Edge 已登录的 Windows 用户可以在 **WSL** 中运行 CLI，在 Edge 打开官方流程提供的同意页面。直接在另一台 Linux 主机注册时，应在那台主机完成授权，不要复制私人浏览器资料或授权缓存。

1. 在 WSL/Linux 安装官方工具，例如 `uv tool install google-colab-cli`，确认 `colab --help` 正常。不要混用 Windows 和 WSL 的解释器、状态目录或客户端。
2. 推荐无头宿主使用 [Google ADC 流程](https://github.com/googlecolab/google-colab-cli/blob/main/docs/04_automation_and_utility.md#authentication-providers-oauth2-vs-adc)：
   ```bash
   gcloud auth application-default login --no-launch-browser \
     --scopes=openid,https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/userinfo.email,https://www.googleapis.com/auth/colaboratory
   colab --auth adc usage
   ```
   如果使用官方 CLI 的 OAuth 密钥环路径，运行 `colab --auth oauth2 usage` 并把桥的 `RENDER_COLAB_AUTH` 设为 `oauth2`。该方式依赖宿主密钥环。若 Google 提示不符合资格、需接受条款、缺少项目权限或授权无效，先解决该提示；不要复制缓存或绕开限制。
3. 确认余额、运行环境与可接受的费用后，手动跑一次 CPU 测试：
   ```bash
   RENDER_BACKEND=colab RENDER_ALLOW_COLAB=1 RENDER_COLAB_INSTALL_BLENDER=1 \
     .venv/bin/python bridge.py --size 256
   colab --auth adc sessions
   ```
   Colab 后端**尚未做账户实测**。若运行时没有 Blender，可由宿主选择开启一次性的系统包安装（上例启用），前提是运行时有权限和可用软件仓库；不保证该环境的 Blender 构建支持 CUDA。只有 CPU、下载、清理全通过后，再试 `RENDER_COLAB_GPU=T4`。不自动升级机型，无真实 CU 硬上限；官方余额看 `colab usage`，不要把预估当预算保证。每阶段有超时，Colab 生命周期由 Google 管理。
4. 流程是 `new → exec → download → stop`。若输出 `cleanup-unconfirmed` 或 `cleanup-required`，先通过同一授权方式检查 `colab sessions`，必要时 `colab stop -s <回执中的会话名>`。确认该会话已经释放后，再移除输出目录中的 `.pending-colab-session`；在此之前不会申请下一个远程任务。

## Codex / ChatGPT Work / 其他 AI

**Codex**：在与桥相同的 Linux 环境运行以下命令。示例默认本地，不会开通 Colab：

```bash
codex mcp add colab_render -- /ABS/PATH/.venv/bin/python /ABS/PATH/server.py
codex mcp list
```

在 Codex 中可选自己的 Astra 型号，然后请求调用 `render_preview`，再用回执 ID 调用 `get_preview_image`。切到 Colab 时，在宿主为该服务设置前述变量并重启客户端。其他支持 stdio 的客户端把同一解释器和脚本指定为 MCP 命令即可。

**ChatGPT Work**：这个版本只有本地 stdio；源码上传到 GitHub 不会安装插件，也不会部署服务。需单独部署带鉴权、单用户隔离及额度控制的远程 MCP，或者在符合条件的工作区配置 [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)，再按[官方流程](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)加入。共享使用前不能直接转发这个单用户进程；不要直接公开端口。具体可用性取决于账户和工作区，不承诺所有 AI 客户端都支持。

## 上游参考与后续顺序

- [googlecolab/google-colab-cli](https://github.com/googlecolab/google-colab-cli)：本项目直接调用的官方无头工具。
- [googlecolab/colab-mcp](https://github.com/googlecolab/colab-mcp)：连接浏览器中的 Colab 笔记本；适合交互，不是此项目的无头后端。
- [Colab FAQ](https://research.google.com/colaboratory/faq.html)：运行时空闲回收及最大寿命。[Colab Enterprise](https://docs.cloud.google.com/colab/docs/reference/rest) 是独立计费与 IAM 选项，不默认开通。
- 后续依次验证：真实 Colab CPU → 单卡 GPU → 用户明确授权的素材导入与隔离 → 成本限制 → 私有远程 MCP。发布源代码与运行服务是两个动作。
