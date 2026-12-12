"""Run a real local Blender render over MCP stdio; no network."""
import asyncio
import hashlib
import base64
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    assert shutil.which("blender")
    server = Path(__file__).resolve().parents[1] / "server.py"
    with tempfile.TemporaryDirectory() as root:
        config = StdioServerParameters(command=sys.executable, args=[str(server)],
            env={**os.environ, "RENDER_BACKEND": "local", "RENDER_OUTPUT_DIR": root})
        async with stdio_client(config) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                names = {t.name for t in (await session.list_tools()).tools}
                assert names == {"render_preview", "get_preview_image", "recover_render_runtime"}, names
                result = await session.call_tool("render_preview", {"size": 256, "palette": "amber"})
                assert not result.isError, result
                receipt = json.loads(result.content[0].text)
                assert receipt["status"] == "ok", receipt
                fetched = await session.call_tool("get_preview_image", {"id": receipt["id"]})
                assert not fetched.isError, fetched
                body = base64.b64decode(fetched.content[0].data)
                assert hashlib.sha256(body).hexdigest() == receipt["sha256"]
                print(f'MCP → Blender → PNG: {receipt["width"]}x{receipt["height"]}, {len(body)} bytes, SHA-256 matched')

if __name__ == "__main__":
    asyncio.run(main())
