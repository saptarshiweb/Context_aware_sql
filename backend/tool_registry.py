"""
Tool registry: converts MCP tool schemas → Gemini FunctionDeclarations
and maintains a dispatch map so the agent knows which MCP server owns
each tool.

Uses the current `google-genai` SDK (google.genai).
The registry is built once at startup by introspecting both live MCP sessions.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from google.genai import types as genai_types

from backend.mcp_manager import MCPSessions

logger = logging.getLogger(__name__)


# ── Type mapping ───────────────────────────────────────────────────────────────

_MCP_TYPE_TO_GENAI: dict[str, str] = {
    "string": "STRING",
    "number": "NUMBER",
    "integer": "INTEGER",
    "boolean": "BOOLEAN",
    "array": "ARRAY",
    "object": "OBJECT",
}


def _json_schema_to_genai_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """
    Recursively convert a JSON Schema dict to the subset understood by
    Gemini's ``Schema`` type.
    """
    if not schema:
        return {"type": "OBJECT", "properties": {}}

    result: dict[str, Any] = {}

    raw_type = schema.get("type", "string")
    result["type"] = _MCP_TYPE_TO_GENAI.get(raw_type, "STRING")

    if "description" in schema:
        result["description"] = schema["description"]

    if "properties" in schema:
        result["properties"] = {
            k: _json_schema_to_genai_schema(v)
            for k, v in schema["properties"].items()
        }

    if "required" in schema:
        result["required"] = schema["required"]

    if "items" in schema:
        result["items"] = _json_schema_to_genai_schema(schema["items"])

    if "enum" in schema:
        result["enum"] = schema["enum"]

    return result


# ── Registry dataclass ─────────────────────────────────────────────────────────


@dataclass
class ToolRegistry:
    """
    Holds:
    - ``declarations``  : list of Gemini FunctionDeclaration objects.
    - ``dispatch_map``  : tool_name → server_name (``"mysql"`` | ``"confluence"``).
    """

    declarations: list[genai_types.FunctionDeclaration] = field(default_factory=list)
    dispatch_map: dict[str, str] = field(default_factory=dict)


# ── Builder ────────────────────────────────────────────────────────────────────


async def build_tool_registry(sessions: MCPSessions) -> ToolRegistry:
    """
    Introspect all tools exposed by the running MCP sessions and convert
    each one to a Gemini FunctionDeclaration.

    Called once at FastAPI startup — no hardcoding required.
    """
    registry = ToolRegistry()

    server_map = {
        "mysql": sessions.mysql,
        "confluence": sessions.confluence,
    }

    for server_name, session in server_map.items():
        if session is None:
            logger.warning(
                "Skipping tool introspection for %r — session not available.",
                server_name,
            )
            continue

        try:
            tools_response = await session.list_tools()
            tools = tools_response.tools
        except Exception as exc:
            logger.error(
                "Failed to list tools from %r MCP server: %s",
                server_name,
                exc,
                exc_info=True,
            )
            continue

        for tool in tools:
            try:
                input_schema = tool.inputSchema or {}
                genai_params = _json_schema_to_genai_schema(input_schema)

                declaration = genai_types.FunctionDeclaration(
                    name=tool.name,
                    description=tool.description or f"MCP tool: {tool.name}",
                    parameters=genai_params,
                )

                registry.declarations.append(declaration)
                registry.dispatch_map[tool.name] = server_name

                logger.debug(
                    "Registered tool %r from server %r", tool.name, server_name
                )

            except Exception as exc:
                logger.warning(
                    "Could not register tool %r from %r: %s",
                    tool.name,
                    server_name,
                    exc,
                )

    logger.info(
        "Tool registry built: %d tools registered — %s",
        len(registry.declarations),
        list(registry.dispatch_map.keys()),
    )
    return registry
