# Codex：直接安装工具或安装插件

二选一即可。Windows 优先在 **WSL** 中运行 Codex CLI；插件在原生 Windows 执行器上的启动未验证。两个入口默认使用本地 Blender，无需登录 Google。

## A. 直接注册 MCP（推荐）

先安装 Codex CLI、`uv` 和 Blender，并确认都在当前终端的 PATH 上。然后：

```bash
git clone https://github.com/wangsiyi7/colab-render-bridge.git
cd colab-render-bridge
sh scripts/install-codex.sh
codex mcp list
```

如果已经克隆，先更新仓库，再运行脚本。单独安装的 `colab_render_cloud` 仍指向原来的本地 checkout：更新 marketplace 不会自动更新它。请在本机用 `codex mcp get colab_render_cloud` 找到启动用的 checkout，在那里更新源码并重新打开 Codex；不要把本机配置或凭证内容发到聊天。注册名为 `colab_render`，不覆盖已有同名配置。重新打开同一环境中的 Codex，发一句：

> 用 colab_render 的 render_preview 生成 256px 的 jade 小样，再用 get_preview_image 返回 PNG 和 SHA-256。

`codex mcp remove colab_render` 可移除此配置，不删输出文件。

## B. 从 GitHub 安装 Codex 插件

要求一个支持本地插件的 Codex 客户端，以及能被客户端找到的 `uv` 和 Blender。在支持 `codex plugin add` 的 CLI：

```bash
codex plugin marketplace add wangsiyi7/colab-render-bridge
codex plugin add colab-render-bridge@colab-render-tools
codex plugin list
```

也可在 Codex / ChatGPT 桌面端的 Plugins 从 **Colab Render Tools** 安装；目录是否出现取决于客户端版本、执行器和工作区策略。更新前可先用 `codex plugin marketplace upgrade colab-render-tools` 刷新目录。这个插件是 GitHub 分发的本地插件，**不是 OpenAI 公共插件商店已审核的条目**。[OpenAI 插件打包文档](https://developers.openai.com/plugins/build/plugins)

不要同时安装插件和同名的直接 MCP，以免看到重复或相互覆盖的工具。

## 可选：单独装载 Google Colab 后端

你的 Colab 浏览器登录不等于 Codex 工具获得授权。先在**执行 Codex 的同一台主机**安装 [Google 官方 Colab CLI](https://github.com/googlecolab/google-colab-cli)，按[部署文档](SETUP.md#启用-colab-后端)完成官方 ADC 授权，再明确注册另一个名称：

```bash
sh scripts/install-codex.sh --colab
codex mcp list
```

此入口注册 `colab_render_cloud`，需要可读的 Google ADC 文件（默认用户 ADC 路径，或宿主显式设置的 `GOOGLE_APPLICATION_CREDENTIALS`）。只把路径写入本地 Codex 配置，不读取或复制凭证内容。无需 GPU，默认按任务启动 CPU，取回文件后停止并复核会话已释放。首次可能在临时运行时安装 Blender。Colab 额度和使用条件由 Google 管理。

如果任务返回 `cleanup-unconfirmed` 或 `cleanup-required`，先调用同一工具上的 `recover_render_runtime`。它只处理桥记录的会话，绝不会停掉其他 Notebook。客户端中断时，独立任务进程会继续；宿主崩溃或长期断网时，必须恢复连接后再确认清理。

**已验证：** Colab CPU Notebook 的渲染、下载原件与会话释放；Linux 上 Codex 的 MCP 注册及本地插件发现/加载，并可用打包后的 MCP 真实渲染。**未验证：** Windows 原生插件启动、通过 Codex 使用你的 Colab ADC（需要另行授权和实测）。这个本地插件也不等于 ChatGPT Work 的托管远程插件。
