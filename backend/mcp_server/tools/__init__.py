"""MCP tool registration modules."""

from mcp.server.mcpserver import MCPServer

from mcp_server.tools.cart_tools import register_cart_tools
from mcp_server.tools.menu_tools import register_menu_tools
from mcp_server.tools.order_tools import register_order_tools
from mcp_server.tools.restaurant_tools import register_restaurant_tools


def register_all_tools(mcp: MCPServer) -> None:
    """Register all eight Twiggy commerce tools on the given MCPServer."""
    register_restaurant_tools(mcp)
    register_menu_tools(mcp)
    register_cart_tools(mcp)
    register_order_tools(mcp)
