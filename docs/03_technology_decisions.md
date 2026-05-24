# 03 — Technology Decisions

Every technology and library used in this project was chosen deliberately. This document records what was chosen and why.

---

## Core Runtime

### Python 3.11+
**Why:** `asyncio` performance improvements in 3.11 matter for a multi-hop agent that holds many concurrent I/O operations open (Gemini API calls, MCP stdio reads). The `match` statement and improved error messages also help with the complex response-parsing logic. Python 3.11+ is required by `google-genai >= 1.0`.

### Node.js 18+
**Why:** The MySQL MCP server (`@liangshanli/mcp-server-mysql`) is a Node.js package, launched as a subprocess. Node.js is not used directly in the Python codebase — it is only a runtime host for the external MCP server binary.

---

## Backend Framework

### FastAPI (`fastapi >= 0.111`)
**Why over Flask/Django:**
- **Native async support** — the agent loop is fully async. FastAPI is built on `asyncio` and handles async endpoints natively. Flask requires workarounds; Django's async support is newer and more complex.
- **Pydantic integration** — request and response validation is automatic via Pydantic models. The `GenerateSQLRequest` and `GenerateSQLResponse` models are validated, serialised, and documented without extra code.
- **Automatic OpenAPI docs** — `http://localhost:8000/docs` is generated automatically for free, useful during development.
- **Lifespan context manager** — FastAPI's `lifespan` parameter provides a clean, explicit hook for startup (spawn MCP servers, build tool registry) and shutdown (terminate subprocesses). This avoids the fragile `@app.on_event` pattern.

### Uvicorn (`uvicorn[standard] >= 0.29`)
**Why:** ASGI server required by FastAPI. The `[standard]` extra includes `uvloop` (faster event loop on Linux/macOS) and `httptools` (faster HTTP parsing). `--reload` during development watches file changes and restarts automatically.

---

## AI / LLM

### Google Gemini (`google-genai >= 1.0`)
**Why Gemini over OpenAI/Anthropic:**
- The PRD specified Gemini.
- `gemini-2.5-flash` has a large context window (1M tokens), which is important when MCP tool results (full schema descriptions, Confluence page contents) are injected into the conversation history.
- Gemini's function-calling API natively supports `AUTO` mode, where the model decides whether to call a tool or produce a final response — this maps directly to the agent loop pattern.

### `google-genai` (not `google-generativeai`)
**Why the new SDK:** `google-generativeai` (the old SDK) is deprecated as of early 2025. The new `google-genai` SDK has:
- Proper async support via `client.aio.models.generate_content`
- `GenerateContentConfig` as a first-class parameter (not global config)
- `FunctionDeclaration`, `Tool`, `ToolConfig`, `FunctionCallingConfig` as typed objects
- Active maintenance and security patches

### Model: `gemini-2.5-flash` (default)
**Why Flash over Pro:**
- Significantly faster response time — important for a tool with up to 10 reasoning hops
- Lower cost per token
- Sufficient capability for schema introspection + SQL generation
- `gemini-2.0-flash` was the original choice but was deprecated June 1, 2026

**Overridable:** Set `GEMINI_MODEL=gemini-2.5-pro` in `.env` for more complex queries.

---

## Model Context Protocol (MCP)

### MCP (`mcp >= 1.0`)
**Why MCP over direct API calls:**

MCP (Model Context Protocol) is the industry-standard protocol for connecting AI models to external tools and data sources. Using MCP instead of custom tool implementations provides:

1. **Standardisation** — any MCP-compliant tool can be plugged in without changes to the agent loop
2. **Schema introspection** — MCP tools declare their input/output schemas, which we convert to Gemini `FunctionDeclaration` objects automatically
3. **Process isolation** — MCP servers run as separate subprocesses, so a crash in the MySQL MCP server does not crash the Python backend
4. **Reusability** — the same MCP servers can be used with other AI models (Claude, GPT-4) without modification

### MySQL MCP: `@liangshanli/mcp-server-mysql`
**Why this package:**
- It is a well-maintained, open MCP-compliant server for MySQL
- Exposes `list_tables`, `describe_table`, and `get_database_info` — exactly the schema introspection tools needed
- Launched via `npx -y` — no global installation required
- **Limitation discovered:** Does not parse a DSN string — reads individual `MYSQL_*` env vars. This was fixed by parsing the DSN in Python (`mcp_manager.py`) and injecting the individual vars into the subprocess environment.

### Confluence MCP: `mcp-atlassian`
**Why this package:**
- Official Atlassian-endorsed MCP server for Confluence
- Launched via `uvx` — zero installation required
- Exposes Confluence search and page retrieval tools
- Uses the Confluence REST API with an API token (not OAuth) — simpler to configure

### `uvx` for running mcp-atlassian
**Why `uvx` over `pip install`:**
- `uvx` (from the `uv` tool) runs a Python CLI tool in an isolated ephemeral environment
- No risk of version conflicts with the project's own virtual environment
- The MCP server process is a subprocess — it does not need to share the Python environment

---

## Database Connectivity

### `pymysql >= 1.1`
**Why pymysql for execution:**

The MySQL MCP server is used for **schema introspection only** — it does not expose a general-purpose query execution tool. To execute the generated SQL and return actual rows, we need a direct database connection.

`pymysql` was chosen over alternatives for these reasons:

| Library | Reason not chosen |
|---|---|
| `mysql-connector-python` | Oracle-maintained, heavier, requires C extensions on some platforms |
| `aiomysql` | Async-native, but adds complexity; our execution path is already offloaded from the async path by FastAPI's `run_in_executor` behaviour |
| `SQLAlchemy` | Full ORM — massive overkill for executing a single pre-written SQL string |
| `pymysql` | Pure Python, no C extensions, lightweight, reliable, simple API |

**Why not use the MCP server for execution too:**
- The MySQL MCP server's tools are schema-introspection tools (`list_tables`, `describe_table`) — not a general `execute_query` tool
- Letting the AI agent execute SQL during its reasoning loop is unsafe — the agent may produce partial, malformed, or exploratory statements during intermediate hops
- The clean architectural separation is: **MCP = AI's eyes on the schema**, **pymysql = deterministic post-generation execution**

---

## Frontend

### Streamlit (`streamlit >= 1.35`)
**Why Streamlit over React/Next.js:**
- The primary users are data analysts and backend engineers — not the team building a consumer product
- Streamlit provides a functional, interactive UI in ~300 lines of Python with no JavaScript
- `st.chat_message`, `st.chat_input`, `st.dataframe`, `st.code` are purpose-built for this exact use case
- Hot-reload during development
- **Limitation:** Streamlit's theming system requires `config.toml` to be set correctly, otherwise custom CSS conflicts with Streamlit's default light theme — discovered and fixed by creating `.streamlit/config.toml` with `base = "dark"`

### `httpx >= 0.27`
**Why httpx over `requests`:**
- `httpx` has an API identical to `requests` but also supports async
- It handles connection timeouts cleanly with a `timeout` parameter at the `Client` level
- Async-ready for future migration

---

## Data Validation

### Pydantic v2 (`pydantic >= 2.7`)
**Why:** FastAPI requires Pydantic for model validation. Pydantic v2 (Rust-backed) is 5-50x faster than v1 for validation, and FastAPI 0.111+ requires it.

**Models defined:**
- `GenerateSQLRequest` — validates the prompt field (min_length=1)
- `GenerateSQLResponse` — structures SQL, sources, warnings, and QueryResult
- `QueryResult` — holds columns, rows, row_count, execution_error
- `ErrorResponse` — standard error envelope

---

## Configuration & Secrets

### `python-dotenv >= 1.0.1`
**Why:** Loads `.env` file variables into `os.environ` at startup. This means the same `.env` file works both when running directly (`python -m uvicorn...`) and when running via shell scripts, without manually sourcing environment variables.

### `.env` + `.env.example` pattern
**Why two files:**
- `.env` contains real secrets and is excluded from version control via `.gitignore`
- `.env.example` is committed to the repository with placeholder values, so new developers know exactly which variables to set without accidentally committing their keys

---

## Logging

### `python-json-logger >= 2.0.7`
**Why structured JSON logging:**
- Every log line is a valid JSON object with `asctime`, `name`, `levelname`, and `message` fields
- Structured logs can be ingested by log aggregation tools (Datadog, CloudWatch, Loki) without parsing
- Makes it easy to grep for specific fields (e.g. `jq '.message' backend.log | grep "hop"`)

---

## Retry & Resilience

### Custom exponential backoff in `agent.py`
**Why not a library (like `tenacity`):**
- The retry logic needs to inspect the error string for `"429"` or `"RESOURCE_EXHAUSTED"` AND extract the `retryDelay` value from the error body
- It also needs to integrate with `asyncio.sleep` (not `time.sleep`)
- A custom 30-line implementation is clearer and has zero extra dependencies for this specific use case

**Behaviour:**
- Retries up to 4 times on 429 errors
- Base delay: 2 seconds, doubles each attempt (2s → 4s → 8s → 16s)
- If the error body contains a `retryDelay` value, uses `max(backoff_delay, suggested_delay)` so we always wait at least as long as Google recommends

---

## Virtual Environment

### `.venv` (standard `venv`)
**Why not conda or Poetry:**
- The project has a flat `requirements.txt` — no complex dependency resolution is needed
- `.venv` is the Python standard and works identically on Windows, macOS, and Linux
- Lightweight — no additional tooling required beyond what ships with Python
