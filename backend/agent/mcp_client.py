"""In-process MCP tool executor bound to the authenticated user context."""

from dataclasses import dataclass
import json
import time
from typing import Any

import anyio

from mcp_server import create_mcp_server
from mcp_server.context import bind_authenticated_user_id, reset_authenticated_user_id

_MCP_SINGLETON = None


def _get_mcp():
    global _MCP_SINGLETON
    if _MCP_SINGLETON is None:
        _MCP_SINGLETON = create_mcp_server()
    return _MCP_SINGLETON


@dataclass
class ToolCallTrace:
    tool: str
    arguments: dict[str, Any]
    is_error: bool
    duration_ms: float
    summary: str
    data: dict[str, Any] | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "arguments": self.arguments,
            "is_error": self.is_error,
            "duration_ms": round(self.duration_ms, 2),
            "summary": self.summary,
            "error": self.error,
        }


def _extract_dict(result: Any) -> dict[str, Any]:
    if hasattr(result, "structured_content") and result.structured_content is not None:
        return dict(result.structured_content)
    if isinstance(result, tuple) and len(result) == 2 and isinstance(result[1], dict):
        return dict(result[1])
    if hasattr(result, "content") and result.content:
        return json.loads(result.content[0].text)
    if isinstance(result, list) and result:
        return json.loads(result[0].text)
    if isinstance(result, dict):
        return result
    return {"value": str(result)}


def _summarize_result(tool_name: str, data: dict[str, Any]) -> str:
    if tool_name == "search_restaurants":
        return f"Found {data.get('total', 0)} matching restaurant(s)"
    if tool_name == "get_menu":
        return f"Loaded {data.get('total', 0)} dishes from {data.get('restaurant_name', 'restaurant')}"
    if tool_name == "add_to_cart":
        return f"Cart updated ({len(data.get('items', []))} item line(s), total ₹{data.get('total', 0):.2f})"
    if tool_name == "view_cart":
        return f"Viewed cart ({len(data.get('items', []))} item line(s), total ₹{data.get('total', 0):.2f})"
    if tool_name == "preview_order":
        return f"Created preview confirmation (total ₹{data.get('total', 0):.2f})"
    if tool_name == "place_order":
        return f"Placed order #{data.get('order_id')} ({data.get('status')})"
    if tool_name == "track_order":
        return f"Order #{data.get('order_id')} status: {data.get('status')}"
    if tool_name == "cancel_order":
        return f"Order #{data.get('order_id')} status: {data.get('status')}"
    return f"Executed {tool_name}"


def call_mcp_tool_as_user(
    user_id: int,
    tool_name: str,
    arguments: dict[str, Any],
) -> ToolCallTrace:
    """Invoke one of the eight official Twiggy MCP tools with verified user context."""
    mcp = _get_mcp()
    start = time.perf_counter()

    async def _invoke():
        token = bind_authenticated_user_id(user_id)
        try:
            return await mcp.call_tool(tool_name, arguments)
        finally:
            reset_authenticated_user_id(token)

    try:
        raw = anyio.run(_invoke)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        is_err = bool(getattr(raw, "is_error", getattr(raw, "isError", False)))
        if is_err:
            msg = raw.content[0].text if getattr(raw, "content", None) else f"{tool_name} failed."
            return ToolCallTrace(
                tool=tool_name,
                arguments=arguments,
                is_error=True,
                duration_ms=elapsed_ms,
                summary=f"{tool_name} rejected",
                error=str(msg),
            )
        data = _extract_dict(raw)
        return ToolCallTrace(
            tool=tool_name,
            arguments=arguments,
            is_error=False,
            duration_ms=elapsed_ms,
            summary=_summarize_result(tool_name, data),
            data=data,
        )
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return ToolCallTrace(
            tool=tool_name,
            arguments=arguments,
            is_error=True,
            duration_ms=elapsed_ms,
            summary=f"{tool_name} rejected",
            error=str(exc),
        )


def list_mcp_tool_definitions() -> list[dict[str, Any]]:
    """Return MCP tool names, descriptions, and JSON input schemas for LLM tool calling."""
    mcp = _get_mcp()
    tools = anyio.run(mcp.list_tools)
    defs: list[dict[str, Any]] = []
    for tool in tools:
        schema = tool.input_schema if hasattr(tool, "input_schema") else tool.inputSchema
        defs.append(
            {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": schema,
            }
        )
    return defs
