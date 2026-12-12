"""Local stdio MCP only. Do not expose this single-owner service anonymously."""
import json
from typing import Literal

from mcp.server.fastmcp import FastMCP, Image
from bridge import artifact, recover, render

mcp = FastMCP("Colab Render Bridge")

@mcp.tool()
def render_preview(size: Literal[256, 512, 768] = 256, angle: int = 25,
                   palette: Literal["jade", "amber", "violet"] = "jade") -> str:
    """Render a preset Blender product-preview scene and return an artifact receipt."""
    return json.dumps(render(size, angle, palette), ensure_ascii=False)

@mcp.tool()
def get_preview_image(id: str) -> Image:
    """Read a previously rendered preview image by its receipt ID."""
    data = artifact(id)
    if data is None:
        raise ValueError("Render not found")
    return Image(data=data, format="png")

@mcp.tool()
def recover_render_runtime() -> str:
    """Retry release of the pending Colab runtime created by this bridge; never stops unrelated sessions."""
    return json.dumps(recover(), ensure_ascii=False)

if __name__ == "__main__":
    mcp.run(transport="stdio")
