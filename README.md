<p align="center">
  <img src="docs/assets/hero.svg" alt="Colab Render Bridge：面向 AI 工作流的无头 Blender 渲染工具" width="960">
</p>

# Colab Render Bridge

**让 AI 调用 Blender 无头渲染，并取回可验证的 PNG。** 默认在本地运行；需要云端算力时，可显式切换到 Google 官方 Colab CLI 后端。渲染完成后返回尺寸、文件大小与 SHA-256 回执。

[一句话部署](#一句话部署) · [快速开始](#快速开始) · [预览与架构](#预览与架构) · [安装 Codex 工具 / 插件](docs/CODEX.md) · [完整部署文档](docs/SETUP.md)

## 一句话部署

复制整行发给你使用的 AI。能运行终端的 AI 可以执行；只有聊天能力的 AI 会给出适合你平台的命令。

```text
请从 https://github.com/wangsiyi7/colab-render-bridge 部署 Colab Render Bridge：在可用的 Linux、macOS 或 WSL 中按 README 安装并先跑本地 MCP 冒烟测试，返回渲染 PNG、SHA-256 和测试结果；如果支持 MCP stdio，再帮我注册工具；没有终端时给我当前平台的可复制命令；默认不启用 Colab、不申请 GPU、不索取凭证。
```

[打开独立纯文本指令](AI-DEPLOY.txt) · [查看手动安装与授权](docs/SETUP.md)

## 在 Google Colab 直接渲染

[在 Colab 打开 CPU 小样](https://colab.research.google.com/github/wangsiyi7/colab-render-bridge/blob/main/notebooks/colab-cpu-preview.ipynb)。保持运行时为 CPU，运行安装和渲染两格。看到 256 × 256 PNG 和 SHA-256 后，运行下载格。不需要自建服务器、启动 GPU、挂载 Drive 或传递凭证。

## 快速开始

**环境：** Python 3.10+、Blender、Linux / macOS；Windows 使用 WSL。以下步骤只执行本地渲染，不启动 Colab。

```bash
git clone https://github.com/wangsiyi7/colab-render-bridge.git
cd colab-render-bridge
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python bridge.py --size 256 --angle 25 --palette jade
```

默认输出到 `~/.colab-render-bridge/`。如需在 Codex 中使用，安装 `uv` 和 Blender 后二选一：

- **装为 MCP 工具：** 在仓库运行 `sh scripts/install-codex.sh`。
- **装为 Codex 插件：** 添加 GitHub marketplace，再安装 `colab-render-bridge@colab-render-tools`。命令和 Windows / WSL 说明见 [Codex 安装指南](docs/CODEX.md)。

在客户端调用 `render_preview` 获取回执，再用回执 ID 调用 `get_preview_image` 取图。其他支持 MCP stdio 的客户端可复用同一入口。ChatGPT Work 的远程 MCP 或安全隧道设置见[部署文档](docs/SETUP.md#接入-codex-与其他客户端)。

## 预览与架构

<p><img src="docs/assets/local-preview.webp" alt="本项目实际用 Blender Cycles 渲染的青绿色圆角立方体" width="256"></p>

真实本地结果，原始 PNG 为 **256 × 256**；上图以 WebP 展示。

```text
AI 客户端 / CLI → 类型校验 → 本地 Blender 或按需 Colab
                                    ↓
                         PNG + 可校验的 JSON 回执
```

| 能力 | v0.1 状态 |
| --- | --- |
| 本地 MCP 调起 Blender、取回图像并核对 SHA-256 | **已通过** |
| 参数校验、并发锁及释放失败时的保护 | **12 项离线测试通过** |
| 浏览器中实际跑通 Colab CPU、原图下载和释放 | **已验证** |
| Codex MCP 经官方 CLI 的云端全链路、GPU、Work 接入 | **待分别实测** |

## 项目范围

v0.1 提供单机、单任务、固定场景的渲染预览。不接收任意脚本或外部 Blender 工程；不读取浏览器 Cookie，不默认申请 GPU，也不承诺永久在线或 CU 硬上限。对于已授权的 Colab 主机，桥按任务申请、下载并释放运行时。必须收到停止响应，并查到自己的运行时已从 Colab 的活动列表消失，工具才确认收尾。客户端中断时独立进程会继续收尾；若宿主整个崩溃或断网，则保留记录并锁住下一单，恢复后用 `recover_render_runtime` 只重试这台实例。设置与故障处理见 [部署文档](docs/SETUP.md)。

源码入口：[CLI / 作业控制](bridge.py) · [MCP 服务](server.py) · [Blender 场景](render_scene.py) · [测试](tests/)
