---
name: colab-render
description: Render a supported Blender preview and retrieve a checksum-verified PNG. Use for smoke tests of the Colab Render Bridge or its preset studio scene, not for arbitrary project files, Python scripts, or Blender scenes.
---

Use the `colab_render` MCP tools:

1. When the user asks to render, call `render_preview` once. Use 256 pixels, angle 25, and jade unless the user requests other supported settings. Do not claim to support arbitrary scenes, user code, or uploaded assets.
2. Check the returned backend and status. For a Colab job, require `cleanup: released` before reporting it complete. For a successful PNG, call `get_preview_image` with the receipt's ID and report the verified dimensions and SHA-256.
3. If cleanup is unconfirmed and the cloud MCP is already authorized, call `recover_render_runtime` to retry releasing only the recorded session. Report unresolved cleanup and do not allocate more runtimes. Never label a local preview as a Colab render.
4. This plugin ships with the local Blender backend. Google browser login is not Colab CLI authorization. For an operator-configured cloud setup, use the repository's setup instructions; never ask for OAuth codes, tokens, cookies, or credential files in chat.
