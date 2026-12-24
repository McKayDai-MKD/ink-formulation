"""Assemble the standard MCP server for a State (H-04)."""

from __future__ import annotations

from inkform.mcp.server import McpServer
from inkform.api.dispatcher import State


def standard_tools(state: State, *, allow_write: bool = False) -> McpServer:
    """The 11-tool MCP server bound to this state.

    Write access is off unless the caller (the runtime) grants it; reads are open.
    """
    return McpServer(state, allow_write=allow_write)
