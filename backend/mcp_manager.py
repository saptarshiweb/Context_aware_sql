"""
MCP subprocess lifecycle manager.

Manages two MCP servers:
  • MySQL   — launched via `npx -y @liangshanli/mcp-server-mysql`
  • Atlassian — launched via `uvx mcp-atlassian`

Each server is communicated with over stdio using the official `mcp` Python SDK.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

logger = logging.getLogger(__name__)


# ── Server definitions ─────────────────────────────────────────────────────────


def _mysql_server_params() -> StdioServerParameters:
    """
    Build StdioServerParameters for the MySQL MCP server.

    The @liangshanli/mcp-server-mysql package reads individual env vars
    (MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DATABASE)
    and does NOT parse the DSN string argument. We parse the DSN here
    and inject the individual vars into the subprocess environment.
    """
    dsn = os.environ["MYSQL_CONNECTION_STRING"]
    parsed = urlparse(dsn)

    host = parsed.hostname or "localhost"
    port = str(parsed.port or 3306)
    user = parsed.username or "root"
    password = parsed.password or ""
    database = (parsed.path or "").lstrip("/")

    logger.info(
        "MySQL MCP: host=%s port=%s user=%s database=%s password_set=%s",
        host, port, user, database, bool(password),
    )

    return StdioServerParameters(
        command="npx",
        args=["-y", "@liangshanli/mcp-server-mysql"],
        env={
            **os.environ,
            "MYSQL_HOST":     host,
            "MYSQL_PORT":     port,
            "MYSQL_USER":     user,
            "MYSQL_PASSWORD": password,
            "MYSQL_DATABASE": database,
        },
    )


def _confluence_server_params() -> StdioServerParameters:
    """Build StdioServerParameters for the Atlassian/Confluence MCP server."""
    return StdioServerParameters(
        command="uvx",
        args=["mcp-atlassian"],
        env={
            **os.environ,
            "CONFLUENCE_URL": os.environ["CONFLUENCE_URL"],
            "CONFLUENCE_USERNAME": os.environ["CONFLUENCE_USERNAME"],
            "CONFLUENCE_API_TOKEN": os.environ["CONFLUENCE_API_TOKEN"],
        },
    )


# ── Public dataclass ───────────────────────────────────────────────────────────


@dataclass
class MCPSessions:
    """Holds live MCP ClientSession objects for each server."""

    mysql: ClientSession | None = field(default=None)
    confluence: ClientSession | None = field(default=None)

    # Keep references to the async context managers so we can exit them cleanly
    _mysql_cm: Any = field(default=None, repr=False)
    _confluence_cm: Any = field(default=None, repr=False)


# ── Lifecycle ──────────────────────────────────────────────────────────────────


async def start_mcp_sessions() -> MCPSessions:
    """
    Spawn both MCP servers and return initialised sessions.

    Raises on the first server that fails to start so that FastAPI can
    report a clear startup error rather than silently degrading.
    """
    sessions = MCPSessions()

    # ── MySQL ──────────────────────────────────────────────────────────────
    try:
        mysql_params = _mysql_server_params()
        mysql_cm = stdio_client(mysql_params)
        read, write = await mysql_cm.__aenter__()
        mysql_session = ClientSession(read, write)
        await mysql_session.__aenter__()
        await mysql_session.initialize()
        sessions.mysql = mysql_session
        sessions._mysql_cm = mysql_cm
        logger.info("MySQL MCP server started successfully.")
    except Exception as exc:
        logger.error("Failed to start MySQL MCP server: %s", exc, exc_info=True)
        raise RuntimeError(f"MySQL MCP server failed to start: {exc}") from exc

    # ── Confluence ─────────────────────────────────────────────────────────
    try:
        conf_params = _confluence_server_params()
        conf_cm = stdio_client(conf_params)
        read, write = await conf_cm.__aenter__()
        conf_session = ClientSession(read, write)
        await conf_session.__aenter__()
        await conf_session.initialize()
        sessions.confluence = conf_session
        sessions._confluence_cm = conf_cm
        logger.info("Confluence MCP server started successfully.")
    except Exception as exc:
        # Confluence failure is non-fatal at startup — the agent can still
        # operate in schema-only mode, but we log a prominent warning.
        logger.warning(
            "Confluence MCP server failed to start (schema-only mode active): %s",
            exc,
        )
        sessions.confluence = None

    return sessions


async def stop_mcp_sessions(sessions: MCPSessions) -> None:
    """Gracefully shut down all MCP server subprocesses."""
    if sessions.confluence is not None:
        try:
            await sessions.confluence.__aexit__(None, None, None)
            if sessions._confluence_cm:
                await sessions._confluence_cm.__aexit__(None, None, None)
            logger.info("Confluence MCP server stopped.")
        except Exception as exc:
            logger.warning("Error stopping Confluence MCP server: %s", exc)

    if sessions.mysql is not None:
        try:
            await sessions.mysql.__aexit__(None, None, None)
            if sessions._mysql_cm:
                await sessions._mysql_cm.__aexit__(None, None, None)
            logger.info("MySQL MCP server stopped.")
        except Exception as exc:
            logger.warning("Error stopping MySQL MCP server: %s", exc)


# ── Tool dispatch ──────────────────────────────────────────────────────────────


async def call_tool(
    sessions: MCPSessions,
    server_name: str,
    tool_name: str,
    arguments: dict[str, Any],
) -> Any:
    """
    Dispatch a tool call to the appropriate MCP server.

    Args:
        sessions:    Live MCPSessions container.
        server_name: ``"mysql"`` or ``"confluence"``.
        tool_name:   MCP tool name.
        arguments:   Argument dict as received from Gemini.

    Returns:
        The raw MCP tool result content.

    Raises:
        ValueError: If the server_name is unrecognised or the session is None.
        RuntimeError: If the MCP call itself fails.
    """
    if server_name == "mysql":
        if sessions.mysql is None:
            raise ValueError("MySQL MCP session is not available.")
        session = sessions.mysql
    elif server_name == "confluence":
        if sessions.confluence is None:
            raise ValueError(
                "Confluence MCP session is not available (check startup logs)."
            )
        session = sessions.confluence
    else:
        raise ValueError(f"Unknown MCP server: {server_name!r}")

    try:
        result = await session.call_tool(tool_name, arguments)
        return result
    except Exception as exc:
        raise RuntimeError(
            f"MCP tool call failed — server={server_name!r}, tool={tool_name!r}: {exc}"
        ) from exc
