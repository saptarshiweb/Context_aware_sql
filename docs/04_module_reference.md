# 04 — Module Reference

Detailed documentation for every file in the project codebase.

---

## Project File Tree

```
d:\Context_aware_sql_generator\
├── .env                            ← Runtime secrets (never committed)
├── .env.example                    ← Committed template with placeholders
├── .gitignore
├── .streamlit\
│   └── config.toml                 ← Streamlit dark theme configuration
├── backend\
│   ├── __init__.py
│   ├── main.py                     ← FastAPI app + lifespan + endpoints
│   ├── agent.py                    ← Gemini multi-turn agent loop
│   ├── mcp_manager.py              ← MCP subprocess lifecycle manager
│   ├── tool_registry.py            ← MCP → Gemini tool schema conversion
│   ├── db.py                       ← Direct MySQL execution via pymysql
│   └── models.py                   ← Pydantic request/response models
├── frontend\
│   └── app.py                      ← Streamlit UI
├── docs\                           ← This documentation folder
├── sample_db.sql                   ← MySQL setup script (saas_db)
├── confluence_page_content.md      ← Confluence page to create
├── INSTRUCTIONS.md                 ← Step-by-step run instructions
├── requirements.txt
└── README.md
```

---

## `backend/main.py` — FastAPI Orchestrator

**Role:** Entry point for the backend server. Owns startup, shutdown, and the two HTTP endpoints.

### Key Constants
```python
REQUIRED_ENV_VARS = [
    "GEMINI_API_KEY",
    "MYSQL_CONNECTION_STRING",
    "CONFLUENCE_URL",
    "CONFLUENCE_USERNAME",
    "CONFLUENCE_API_TOKEN",
]
```
Checked at startup before anything else. If any are missing, the server refuses to start with a clear error message.

### `AppState`
A simple class (not a Pydantic model) holding four singletons that are initialised during the lifespan and shared across all requests:

| Attribute | Type | What it holds |
|---|---|---|
| `sessions` | `MCPSessions` | Live MCP client sessions for MySQL + Confluence |
| `registry` | `ToolRegistry` | Gemini FunctionDeclarations + dispatch map |
| `gemini_client` | `genai.Client` | Configured Gemini client |
| `gemini_model` | `str` | Model name (default: `gemini-2.5-flash`) |

### Lifespan (`@asynccontextmanager`)
The startup/shutdown hook:
1. `load_dotenv()` — loads `.env`
2. Validates all required env vars
3. Creates `genai.Client` with the API key
4. Calls `start_mcp_sessions()` — spawns both MCP subprocesses
5. Calls `build_tool_registry()` — introspects tools from live sessions
6. `yield` — server begins serving requests
7. On shutdown: calls `stop_mcp_sessions()` — graceful subprocess termination

### Endpoints

#### `GET /health`
Returns the current status of all subsystems. Used by the Streamlit sidebar to show the health dashboard.

```json
{
  "status": "ok",
  "tools_registered": "12",
  "mysql_mcp": "up",
  "confluence_mcp": "up",
  "gemini_model": "gemini-2.5-flash"
}
```

#### `POST /generate-sql`
Main endpoint. Flow:
1. Validates `mysql` session is available (returns 503 if not)
2. Validates `registry` and `gemini_client` are ready (returns 503 if not)
3. Calls `run_agent(prompt, sessions, registry, gemini_client, model_name)`
4. Calls `execute_sql(sql)` on the result
5. Returns `GenerateSQLResponse`

**Error responses:**
- `503` — MCP server unavailable or app still initialising
- `502` — Gemini API error (after exhausting retries)

---

## `backend/agent.py` — Gemini Agent Loop

**Role:** Implements the multi-turn AI reasoning loop that produces SQL from a natural-language prompt.

### Constants
```python
MAX_HOPS = 10         # Maximum tool-call iterations before forcing a response
_MAX_RETRIES = 4      # Maximum 429 retry attempts
_RETRY_BASE_DELAY = 2.0  # Initial backoff delay in seconds
```

### System Instruction
A detailed prompt that tells Gemini:
- Always search Confluence first for business definitions
- Then inspect the MySQL schema
- Return ONLY a JSON object with `sql`, `sources`, `warnings` keys
- Add `--` inline SQL comments wherever assumptions are made
- Never wrap JSON in markdown fences

### `run_agent(prompt, sessions, registry, gemini_client, gemini_model_name)`
The main agent function. Returns `dict[str, Any]` with keys `sql`, `sources`, `warnings`.

**Detailed flow:**
1. Build `genai_types.GenerateContentConfig` with:
   - `system_instruction` (the SQL expert instruction)
   - `tools` (list of all FunctionDeclarations from the registry)
   - `tool_config` with `mode="AUTO"` (Gemini decides when to call tools)
2. Seed `contents` with a single user message containing the prompt
3. Loop up to `MAX_HOPS` times:
   - Call `_generate_with_retry()` → get Gemini response
   - Append model response to `contents` (maintain full conversation history)
   - If no `function_call` parts in the response → break (final answer)
   - For each `function_call` part:
     - Look up server name in `registry.dispatch_map`
     - Call `call_tool(sessions, server_name, tool_name, args)`
     - Track Confluence source queries
     - Build `FunctionResponse` part with the result
   - Append all tool results to `contents` as a `user` role message
4. After loop: call `_parse_agent_output(final_text, sources, warnings)`

### `_generate_with_retry(client, model, contents, config, hop)`
Wraps `client.aio.models.generate_content` with exponential backoff:
- On `429 RESOURCE_EXHAUSTED`: wait and retry up to `_MAX_RETRIES` times
- Parses the `retryDelay` value from the error string if present
- On any other error: raises `RuntimeError` immediately

### `_parse_agent_output(raw, extra_sources, extra_warnings)`
Parses the agent's final text response:
1. Strips any accidental markdown fences (` ```json ``` `)
2. Attempts `json.loads()` on the cleaned string
3. If JSON parse succeeds: extracts `sql`, `sources`, `warnings`
4. If JSON parse fails: treats entire raw string as SQL (fallback), adds a warning
5. De-duplicates sources and warnings while preserving order

### `_flatten_mcp_content(content)`
Converts MCP response content (which may be a list of `TextContent` objects) to a plain string for injection into the Gemini conversation.

---

## `backend/mcp_manager.py` — MCP Lifecycle Manager

**Role:** Spawns and terminates MCP server subprocesses. Provides a `call_tool()` dispatcher.

### `_mysql_server_params() → StdioServerParameters`
Builds the launch parameters for the MySQL MCP server.

**Key implementation detail:** The `@liangshanli/mcp-server-mysql` package does not parse a DSN string — it reads individual environment variables. This function:
1. Reads `MYSQL_CONNECTION_STRING` from `os.environ`
2. Parses it with `urllib.parse.urlparse`
3. Extracts `hostname`, `port`, `username`, `password`, `path`
4. Returns `StdioServerParameters` with:
   - `command="npx"`, `args=["-y", "@liangshanli/mcp-server-mysql"]`
   - `env={**os.environ, "MYSQL_HOST": ..., "MYSQL_PORT": ..., ...}`

### `_confluence_server_params() → StdioServerParameters`
Builds launch parameters for the Confluence MCP server:
- `command="uvx"`, `args=["mcp-atlassian"]`
- Injects `CONFLUENCE_URL`, `CONFLUENCE_USERNAME`, `CONFLUENCE_API_TOKEN` into env

### `MCPSessions` (dataclass)
```python
@dataclass
class MCPSessions:
    mysql: ClientSession | None = None
    confluence: ClientSession | None = None
    _mysql_cm: Any = None      # context manager reference for clean shutdown
    _confluence_cm: Any = None
```

### `start_mcp_sessions() → MCPSessions`
Async function that:
1. Starts MySQL MCP — raises `RuntimeError` on failure (MySQL is required)
2. Starts Confluence MCP — logs a WARNING on failure, sets `sessions.confluence = None` (Confluence is optional)
3. Returns populated `MCPSessions`

### `stop_mcp_sessions(sessions)`
Gracefully exits both `ClientSession` and `stdio_client` context managers, which terminates the subprocess.

### `call_tool(sessions, server_name, tool_name, arguments)`
Routes a tool call to the correct MCP session:
- `server_name="mysql"` → `sessions.mysql.call_tool(...)`
- `server_name="confluence"` → `sessions.confluence.call_tool(...)`
- Unknown server or `None` session → raises `ValueError`
- MCP call failure → raises `RuntimeError` with descriptive message

---

## `backend/tool_registry.py` — Tool Registry

**Role:** Converts MCP tool schemas to Gemini `FunctionDeclaration` objects and maintains the routing map.

### `_MCP_TYPE_TO_GENAI`
```python
{
    "string": "STRING",
    "number": "NUMBER",
    "integer": "INTEGER",
    "boolean": "BOOLEAN",
    "array": "ARRAY",
    "object": "OBJECT",
}
```
Maps JSON Schema type strings to Gemini Schema type strings.

### `_json_schema_to_genai_schema(schema) → dict`
Recursively converts a JSON Schema object to the Gemini Schema format. Handles:
- `type` → mapped via `_MCP_TYPE_TO_GENAI`
- `description` → passed through
- `properties` → recursively converted
- `required` → passed through
- `items` → recursively converted (for arrays)
- `enum` → passed through

### `ToolRegistry` (dataclass)
```python
@dataclass
class ToolRegistry:
    declarations: list[FunctionDeclaration]  # fed to Gemini per-request
    dispatch_map: dict[str, str]             # tool_name → "mysql" | "confluence"
```

### `build_tool_registry(sessions) → ToolRegistry`
Async factory called once at startup:
1. For each available session (`mysql`, `confluence`):
   - Calls `session.list_tools()` to get all tools
   - For each tool: converts schema, creates `FunctionDeclaration`, adds to registry
   - Logs a WARNING if a session is unavailable (skips it)
2. Returns the populated `ToolRegistry`

---

## `backend/db.py` — SQL Executor

**Role:** Executes the agent-generated SQL against MySQL and returns structured results.

### `_get_connection() → pymysql.Connection`
Creates a fresh pymysql connection by parsing `MYSQL_CONNECTION_STRING` with `urlparse`. Uses `connect_timeout=10` and `autocommit=False`.

### `execute_sql(sql) → QueryResult`
Main execution function. Never raises — all errors are captured into `QueryResult.execution_error`.

**Flow:**
1. Calls `_extract_first_statement(sql)` — safety measure
2. Opens a pymysql connection
3. Executes the statement
4. If `cursor.description` is set (SELECT): fetches up to `MAX_ROWS=500` rows, serialises each row
5. If no `cursor.description` (DML): commits, returns `row_count`
6. On any exception: returns `QueryResult(execution_error=str(exc))`

### `_extract_first_statement(sql) → str`
Processes the raw SQL string:
1. Removes `--` single-line comments with regex
2. Removes `/* */` block comments with regex
3. Splits on `;` and takes the first element
4. Strips whitespace

This ensures that even if Gemini outputs multiple SQL statements separated by semicolons, only the first one is executed.

### `_serialize_row(row: tuple) → list`
Converts a database row tuple to a JSON-safe list. Type mapping:

| Python type | JSON representation |
|---|---|
| `None` | `null` |
| `Decimal` | `float` |
| `datetime` | `"2026-05-24 09:00:00"` (ISO 8601 space separator) |
| `date` | `"2026-05-24"` |
| `timedelta` | `str(val)` |
| `bytes` | `val.decode("utf-8", errors="replace")` |
| all others | passed through unchanged |

---

## `backend/models.py` — Pydantic Models

### `GenerateSQLRequest`
```python
class GenerateSQLRequest(BaseModel):
    prompt: str  # min_length=1
```

### `QueryResult`
```python
class QueryResult(BaseModel):
    columns: list[str]           # Column names (empty for DML)
    rows: list[list[Any]]        # Row data (empty for DML)
    row_count: int               # Rows returned (SELECT) or affected (DML)
    execution_error: str | None  # Set if execution failed
```

### `GenerateSQLResponse`
```python
class GenerateSQLResponse(BaseModel):
    sql: str                     # The generated SQL query
    sources: list[str]           # Confluence pages referenced
    warnings: list[str]          # Non-fatal caveats
    result: QueryResult | None   # Execution results (None if SQL was empty)
```

### `ErrorResponse`
```python
class ErrorResponse(BaseModel):
    error: str
    detail: str | None
```

---

## `frontend/app.py` — Streamlit UI

**Role:** Chat-style interface for prompt input, SQL display, and result rendering.

### Configuration
- Page layout: `wide`
- Theme: Defined by `.streamlit/config.toml` (dark base, violet primary)
- CSS: Custom dark design system injected via `st.markdown(..., unsafe_allow_html=True)`

### Color System (CSS custom classes)
| Class | Background | Border | Text | Used for |
|---|---|---|---|---|
| `.chip-source` | `#0c1f12` | `#166534` | `#4ade80` | Confluence source references |
| `.chip-warning` | `#1c1408` | `#92400e` | `#fbbf24` | Warnings and assumptions |
| `.chip-error` | `#1f0a0a` | `#991b1b` | `#f87171` | SQL execution errors |
| `.chip-success` | `#0c1f12` | `#166534` | `#4ade80` | DML success messages |
| `.section-label` | transparent | none | `#6366f1` | Section headings (uppercase) |

### Key Functions

#### `check_backend_health() → dict | None`
GETs `/health` with a 5-second timeout. Returns the JSON response or `None` on failure. Called on sidebar render and on "Refresh Status" button click.

#### `call_generate_sql(prompt) → dict`
POSTs to `/generate-sql` with a 180-second timeout. Raises `httpx.HTTPStatusError` on 4xx/5xx, `httpx.ConnectError` if backend is down.

#### `status_html(label, ok) → str`
Returns an HTML string with a green `UP` or red `DOWN` badge.

#### `_render_response(data) → None`
Renders a complete agent response in the chat:
1. Confluence sources as `.chip-source` divs
2. Generated SQL via `st.code(sql, language="sql")`
3. Query results via `st.dataframe(pd.DataFrame(rows, columns=columns))`
4. Warnings as `.chip-warning` divs

### Session State
```python
st.session_state.messages   # list of {"role": "user"|"assistant", "content"/"data": ...}
st.session_state.backend_status  # cached health response
st.session_state.prefill_prompt  # set by sidebar example buttons
```

---

## `.streamlit/config.toml` — Theme Configuration

```toml
[theme]
base = "dark"
backgroundColor = "#07090f"
secondaryBackgroundColor = "#0d1117"
primaryColor = "#6366f1"
textColor = "#e2e8f0"
font = "sans serif"
```

**Why this file is critical:** Without `base = "dark"`, Streamlit renders all widgets using light-theme defaults (dark text, light backgrounds). Custom CSS alone cannot override all widget internals — the `config.toml` sets the root CSS variables that Streamlit's component library reads. Not having this file was the root cause of the "white text on white background" contrast failures observed before it was created.

---

## `sample_db.sql` — Sample Database

A complete MySQL script that creates the `saas_db` database with 6 tables and realistic seed data. Designed so that the example prompts in the sidebar produce meaningful, non-trivial results. See [06_data_model.md](./06_data_model.md) for the full schema documentation.

---

## `confluence_page_content.md` — Confluence Page Content

Markdown content to paste into a Confluence page titled "SaaS Platform — Data & Business Definitions". Defines all business terms that appear in natural-language queries:
- Enterprise customer definition
- Active subscription (3-condition rule)
- MRR calculation rules
- Revenue recognition
- Churned/suspended customer states
- Dormant user definition

---

## `requirements.txt`

```
fastapi>=0.111.0
uvicorn[standard]>=0.29.0
streamlit>=1.35.0
google-genai>=1.0.0
mcp>=1.0.0
python-dotenv>=1.0.1
httpx>=0.27.0
pydantic>=2.7.0
python-json-logger>=2.0.7
pymysql>=1.1.0
```
