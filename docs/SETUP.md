# 部署与验证

[返回项目首页](../README.md) · [一句话部署](../AI-DEPLOY.txt)

## 快速开始

支持 Linux 和 macOS；Windows 建议在 **WSL** 中运行。需要 Python 3.10+、Blender（`blender` 在 PATH 上）和Git。

```bash
git clone https://github.com/wangsiyi7/colab-render-bridge.git
cd colab-render-bridge
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python bridge.py --size 256 --angle 25 --palette jade
```

参数：`--size 256|512|768`、`--angle 0–359`、`--palette jade|amber|violet`。默认在 `~/.colab-render-bridge/` 下写入同一 ID 的 `.png` 和 `.json` 文件；用 `RENDER_OUTPUT_DIR` 可以指定其他目录。回执中 `status: ok` 且 `artifact_status: saved` 表示产物通过检查并已写入。

## 接入 Codex 与其他客户端

在运行桥的同一个 Linux/macOS 或 WSL 环境里注册：

```bash
codex mcp add colab_render -- "$PWD/.venv/bin/python" "$PWD/server.py"
codex mcp list
```

在 Codex 里选用可用的 Astra 型号，然后可以这样发起第一次调用：

> 用 `render_preview` 生成 256px 的 jade 场景，旋转 25°。用返回的 ID 调用 `get_preview_image`，把图和回执给我。

其他支持 MCP stdio 的客户端可复用同一解释器和脚本；支持终端但不支持 MCP 的工具可以调用 `bridge.py`。**普通 ChatGPT / ChatGPT Work 不能直接连接这个本地 stdio 服务。** Work 接入需要独立部署受鉴权保护的远程 MCP，或在适用工作区配置 [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)。不要匿名公开这个单用户服务。

## 启用 Colab 后端

**一次正式授权，之后无头执行。** 长期保留的是客户端配置和可撤销的 Google 授权，而不是 Colab 虚拟机。Edge 可用于首次确认；本项目不读取或复制 Edge Cookie、浏览器会话或登录凭证。每个云任务单独申请并在结束后释放。

1. 在运行 MCP 的同一个 WSL/Linux/macOS 宿主安装 [Google 官方 Colab CLI](https://github.com/googlecolab/google-colab-cli)，例如 `uv tool install google-colab-cli`。
2. 若使用 ADC 并已安装 Google Cloud SDK，按下面步骤授权。浏览器中的授权码只填回官方终端提示，不进入聊天、仓库或日志。也可使用 `colab --auth oauth2 usage` 和官方密钥环，并设置 `RENDER_COLAB_AUTH=oauth2`。参见 [Google 认证文档](https://github.com/googlecolab/google-colab-cli/blob/main/docs/04_automation_and_utility.md)。

   ```bash
   gcloud auth application-default login --no-launch-browser \
     --scopes=openid,https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/userinfo.email,https://www.googleapis.com/auth/colaboratory
   colab --auth adc usage
   ```

3. 确认额度和可接受的费用后，从单张 CPU 图开始：

   ```bash
   RENDER_BACKEND=colab RENDER_ALLOW_COLAB=1 RENDER_COLAB_INSTALL_BLENDER=1 \
     .venv/bin/python bridge.py --size 256
   colab --auth adc sessions
   ```

安装开关允许在缺少 Blender 的运行时尝试安装系统包，需要运行时允许安装并能访问软件仓库。只有 CPU 渲染、取回 PNG 和清理都验证通过后，再考虑用 `RENDER_COLAB_GPU=T4` 试 GPU。GPU 可用性、CUDA 支持与费用取决于运行时和账户；本项目不提供 CU 硬上限或永久在线承诺。[Colab 运行时限制](https://research.google.com/colaboratory/faq.html)

云端状态 `ok` 要求：产物已通过检查，官方 CLI 已确认停止，随后 `colab sessions` 也确认它已退出活动列表。只停止 Blender 或断开 MCP 不算结束。桥不会使用 `colab stop --all`。

如果返回 `cleanup-unconfirmed` 或 `cleanup-required`，先用同一宿主、同一 Google 账户调用 `recover_render_runtime`，或在云端配置不变的终端运行 `python bridge.py --recover`。在确认前桥不会发起新的云任务。若主机断电、网络中断或分配超时后未取得会话身份，远端不能承诺立即停止；用 Colab 的「管理会话」核实，发现本次会话还在就终止该会话。不要把“列表不可用”视为已释放。即便列表命令返回成功和空列表，只要同时输出诊断，也不会确认释放。

## 验证状态

| 检查项 | v0.1 状态 |
| --- | --- |
| 本地 CPU：MCP 发起渲染、取回 PNG 并比对 SHA-256 | **已通过**（Linux / Blender 4.3.2） |
| 参数校验、锁、失败清理与未确认释放时阻止重复申请 | **12 项离线测试通过** |
| 浏览器 Colab CPU：渲染、下载、释放 | **已验证** |
| CLI 经 Codex 调用 Colab；GPU、计费 | **待实测** |
| Codex / Astra 实际注册及 ChatGPT Work 私有远程接入 | **待配置验证** |

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tests/live_local_mcp.py
```

## 当前范围与后续

v0.1 面向单人、单任务的固定场景预览。不接收外来 Blender 工程、Python 脚本或任意文件路径；也未提供多用户队列、远程鉴权或自动额度管理。接下来依次验证真实 Colab CPU、单卡 GPU、受控素材导入和私有远程接入。

上游：[Google Colab CLI（无头运行）](https://github.com/googlecolab/google-colab-cli) · [Google Colab MCP（浏览器笔记本交互）](https://github.com/googlecolab/colab-mcp) · [Colab Enterprise API（独立 IAM 和计费）](https://docs.cloud.google.com/colab/docs/reference/rest)
