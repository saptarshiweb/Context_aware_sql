"""
FastAPI orchestrator for the Context-Aware SQL Generator.

Startup:
  1. Validates required env vars and fails fast if any are missing.
  2. Creates a google.genai.Client with the provided API key.
  3. Spawns MCP subprocesses (MySQL + Confluence) and builds the tool registry.

Runtime:
  POST /generate-sql  →  runs the Gemini agent loop  →  returns structured SQL.

Shutdown:
  Gracefully terminates all MCP subprocesses.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from pythonjsonlogger import jsonlogger

from backend.agent import run_agent
from backend.db import execute_sql
from backend.mcp_manager import MCPSessions, start_mcp_sessions, stop_mcp_sessions
from backend.models import ErrorResponse, GenerateSQLRequest, GenerateSQLResponse
from backend.tool_registry import ToolRegistry, build_tool_registry

# ── Logging setup ──────────────────────────────────────────────────────────────

handler = logging.StreamHandler()
handler.setFormatter(
    jsonlogger.JsonFormatter("%(asctime)s %(name)s %(levelname)s %(message)s")
)
logging.basicConfig(level=logging.INFO, handlers=[handler])
logger = logging.getLogger(__name__)


# ── Required environment variables ─────────────────────────────────────────────

REQUIRED_ENV_VARS: list[str] = [
    "GEMINI_API_KEY",
    "MYSQL_CONNECTION_STRING",
    "CONFLUENCE_URL",
    "CONFLUENCE_USERNAME",
    "CONFLUENCE_API_TOKEN",
]


# ── Available Gemini models ────────────────────────────────────────────────────

AVAILABLE_MODELS: list[dict] = [
    {"id": "gemini-2.5-flash",      "name": "Gemini 2.5 Flash",      "tier": "fast",     "free_tier": True},
    {"id": "gemini-2.5-pro",        "name": "Gemini 2.5 Pro",        "tier": "balanced", "free_tier": False},
    {"id": "gemini-2.0-flash",      "name": "Gemini 2.0 Flash",      "tier": "fast",     "free_tier": True},
    {"id": "gemini-2.0-flash-lite", "name": "Gemini 2.0 Flash‑Lite", "tier": "lite",     "free_tier": True},
]

DEFAULT_MODEL_ID = "gemini-2.5-flash"


# ── Application state ──────────────────────────────────────────────────────────


class AppState:
    sessions: MCPSessions | None = None
    registry: ToolRegistry | None = None
    gemini_client: genai.Client | None = None
    gemini_model: str = DEFAULT_MODEL_ID


app_state = AppState()


# ── Lifespan ───────────────────────────────────────────────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage startup and shutdown of MCP sessions."""
    load_dotenv()

    # Validate env vars
    missing = [v for v in REQUIRED_ENV_VARS if not os.getenv(v)]
    if missing:
        logger.error("Missing required environment variables: %s", missing)
        raise RuntimeError(
            f"Missing required environment variables: {', '.join(missing)}. "
            "Please fill in your .env file."
        )

    # Resolve model name (can be overridden via env)
    app_state.gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    # Initialise Gemini client (new SDK)
    app_state.gemini_client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    logger.info("Gemini client initialised. Model: %s", app_state.gemini_model)

    # Start MCP servers
    logger.info("Starting MCP servers…")
    try:
        app_state.sessions = await start_mcp_sessions()
    except RuntimeError as exc:
        logger.error("Critical: MySQL MCP server unavailable at startup. %s", exc)
        raise

    # Build tool registry
    logger.info("Building tool registry from live MCP sessions…")
    app_state.registry = await build_tool_registry(app_state.sessions)
    logger.info(
        "Application ready. %d tools registered.",
        len(app_state.registry.declarations),
    )

    yield  # ←── Server runs here

    # Shutdown
    logger.info("Shutting down MCP servers…")
    if app_state.sessions:
        await stop_mcp_sessions(app_state.sessions)
    logger.info("Shutdown complete.")


# ── FastAPI app ────────────────────────────────────────────────────────────────


app = FastAPI(
    title="Context-Aware SQL Generator",
    description=(
        "Generates semantically correct MySQL queries from natural-language prompts "
        "by combining Confluence business documentation with live MySQL schema "
        "introspection, powered by a Gemini agent loop over MCP."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Streamlit on localhost:8501
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Endpoints ──────────────────────────────────────────────────────────────────


@app.get("/health", tags=["ops"])
async def health() -> dict[str, str]:
    """Quick health-check — confirms the server is up and tools are registered."""
    tools_count = (
        len(app_state.registry.declarations) if app_state.registry else 0
    )
    mysql_ok = (
        app_state.sessions is not None and app_state.sessions.mysql is not None
    )
    conf_ok = (
        app_state.sessions is not None and app_state.sessions.confluence is not None
    )
    return {
        "status": "ok",
        "tools_registered": str(tools_count),
        "mysql_mcp": "up" if mysql_ok else "down",
        "confluence_mcp": "up" if conf_ok else "down",
        "gemini_model": app_state.gemini_model,
    }


@app.get("/models", tags=["ops"])
async def list_models() -> dict:
    """Return the list of available Gemini models and the current default."""
    return {
        "models": AVAILABLE_MODELS,
        "default": app_state.gemini_model,
    }


@app.post(
    "/generate-sql",
    response_model=GenerateSQLResponse,
    responses={
        502: {"model": ErrorResponse, "description": "Gemini API error"},
        503: {"model": ErrorResponse, "description": "MySQL MCP unavailable"},
    },
    tags=["sql"],
)
async def generate_sql(request: GenerateSQLRequest) -> GenerateSQLResponse:
    """
    Generate a MySQL query from a natural-language prompt.

    The agent will:
    1. Search Confluence for relevant business context.
    2. Introspect the MySQL schema to identify tables and columns.
    3. Produce a commented SQL query aligned with both sources.
    """
    if app_state.sessions is None or app_state.sessions.mysql is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "MySQL MCP server is unavailable. "
                "Cannot generate SQL without schema context."
            ),
        )

    if app_state.registry is None or app_state.gemini_client is None:
        raise HTTPException(
            status_code=503,
            detail="Server is still initialising. Please retry in a moment.",
        )

    # Use per-request model if provided, otherwise fall back to server default
    model_to_use = request.model or app_state.gemini_model
    logger.info("Received prompt: %s  |  model: %s", request.prompt[:200], model_to_use)

    try:
        result = await run_agent(
            prompt=request.prompt,
            sessions=app_state.sessions,
            registry=app_state.registry,
            gemini_client=app_state.gemini_client,
            gemini_model_name=model_to_use,
        )
    except RuntimeError as exc:
        logger.error("Agent failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=502, detail=str(exc))

    # ── Execute the generated SQL ──────────────────────────────────────────
    sql = result["sql"]
    query_result = None
    if sql and sql.strip():
        logger.info("Executing generated SQL...")
        query_result = execute_sql(sql)
        if query_result.execution_error:
            logger.warning("SQL execution error: %s", query_result.execution_error)
        else:
            logger.info("SQL executed: %d rows returned.", query_result.row_count)

    return GenerateSQLResponse(
        sql=sql,
        sources=result["sources"],
        warnings=result["warnings"],
        result=query_result,
    )
