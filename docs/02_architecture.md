# 02 — Technical Architecture

## System Overview

The system is composed of four major runtime components that work together in a pipeline:

```
┌─────────────────────────────────────────────────────────────────────┐
│  USER BROWSER                                                       │
│  Streamlit frontend  (localhost:8501)                               │
│  · Chat input, SQL display, result table                           │
└──────────────────────┬──────────────────────────────────────────────┘
                       │ HTTP POST /generate-sql
                       │ HTTP GET  /health
                       ▼
┌─────────────────────────────────────────────────────────────────────┐
│  FASTAPI BACKEND  (localhost:8000)                                  │
│  · Validates request                                                │
│  · Calls Gemini agent loop                                         │
│  · Executes generated SQL via pymysql                              │
│  · Returns structured JSON response                                │
└──────┬──────────────────────────────────┬───────────────────────────┘
       │  stdio (MCP protocol)            │  stdio (MCP protocol)
       ▼                                  ▼
┌──────────────────┐             ┌────────────────────┐
│  MySQL MCP       │             │  Confluence MCP    │
│  Node.js process │             │  Python process    │
│  (npx)           │             │  (uvx)             │
│                  │             │                    │
│  Tools:          │             │  Tools:            │
│  · list_tables   │             │  · search pages    │
│  · describe_table│             │  · get page content│
│  · get_db_info   │             │                    │
└────────┬─────────┘             └─────────┬──────────┘
         │ TCP                             │ HTTPS
         ▼                                 ▼
┌─────────────────┐             ┌──────────────────────┐
│  MySQL Server   │             │  Atlassian Cloud     │
│  saas_db        │             │  Confluence REST API │
└─────────────────┘             └──────────────────────┘

         Additionally, FastAPI connects directly to MySQL for execution:
         FastAPI backend → pymysql → MySQL Server
```

---

## Component Descriptions

### 1. Streamlit Frontend (`frontend/app.py`)

The user-facing layer. Implemented as a single-page Streamlit application.

**Responsibilities:**
- Render a chat-style interface for prompt input
- Call `POST /generate-sql` on the FastAPI backend
- Call `GET /health` to show backend/MCP server status in the sidebar
- Display the generated SQL in a syntax-highlighted code block
- Display query results in an interactive `st.dataframe` table
- Show Confluence sources and warnings as styled text blocks

**Communication:** HTTP via the `httpx` library. Uses a 180-second timeout to accommodate multi-hop agent reasoning.

**State management:** Streamlit session state (`st.session_state`) holds the chat message history for the duration of the session.

---

### 2. FastAPI Backend (`backend/main.py`)

The orchestration layer. A Python async HTTP server.

**Responsibilities:**
- Validate all required environment variables at startup — fails fast if any are missing
- Spawn and manage the lifecycle of both MCP subprocess servers
- Build the tool registry from live MCP introspection
- Expose `POST /generate-sql` and `GET /health` endpoints
- Invoke the Gemini agent loop for each request
- Execute the generated SQL via pymysql after the agent produces it
- Return a structured JSON response

**Startup sequence (lifespan):**
```
1. load_dotenv()                → load .env file
2. Validate REQUIRED_ENV_VARS   → fail fast if missing
3. genai.Client(api_key=...)    → initialise Gemini client
4. start_mcp_sessions()         → spawn MySQL MCP and Confluence MCP subprocesses
5. build_tool_registry()        → introspect live MCP tools → build Gemini declarations
6. yield                        → server is ready to accept requests
```

---

### 3. Gemini Agent Loop (`backend/agent.py`)

The AI reasoning layer. Implements a multi-turn conversation with Gemini using the MCP tools.

**Responsibilities:**
- Accept a user prompt and turn it into a multi-hop reasoning conversation
- Feed Gemini a system instruction that mandates consulting Confluence first, then the schema
- Detect `function_call` parts in Gemini's response and dispatch them to the correct MCP server
- Inject `function_response` parts back into the conversation history
- Repeat until Gemini produces a final text response (no more tool calls)
- Parse the final response as structured JSON: `{ sql, sources, warnings }`
- Handle Gemini 429 rate-limit errors with exponential backoff retry

**Iteration cap:** 10 hops maximum. If the agent has not produced a final SQL by hop 10, a warning is appended and whatever partial response exists is returned.

---

### 4. MCP Servers (`backend/mcp_manager.py`)

Two external processes managed as subprocesses by the FastAPI backend, communicating via the Model Context Protocol over stdio.

#### MySQL MCP Server
- **Package:** `@liangshanli/mcp-server-mysql` (Node.js, launched via `npx`)
- **Purpose:** Exposes the MySQL database as AI-callable schema introspection tools
- **Key detail:** Reads `MYSQL_HOST`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE`, `MYSQL_PORT` from environment variables — does NOT parse a DSN string. The Python backend parses the DSN and injects these vars into the subprocess environment.

#### Confluence MCP Server
- **Package:** `mcp-atlassian` (Python, launched via `uvx`)
- **Purpose:** Exposes the Atlassian Confluence REST API as AI-callable search and retrieval tools
- **Failure mode:** Non-fatal at startup. If Confluence is unavailable, the backend continues in schema-only mode. A warning is added to every response noting that Confluence context was not available.

---

### 5. Tool Registry (`backend/tool_registry.py`)

A bridge built at startup between the MCP world and the Gemini world.

**What it does:**
- Calls `session.list_tools()` on both MCP sessions to get all available tool definitions
- Converts each MCP tool's JSON Schema parameter definition into a `genai_types.FunctionDeclaration`
- Maintains a `dispatch_map: { tool_name → server_name }` so the agent knows which MCP server to route each tool call to
- This is done **once at startup** — not per-request — so there is zero overhead during inference

---

### 6. SQL Executor (`backend/db.py`)

A direct MySQL execution layer, completely separate from the MCP stack.

**What it does:**
- Parses `MYSQL_CONNECTION_STRING` using `urllib.parse.urlparse`
- Opens a fresh pymysql connection per request
- Extracts only the first SQL statement from the agent's output (safety measure)
- Strips `--` comments and `/* */` block comments before execution
- Returns `columns`, `rows` (capped at 500), and `row_count` for SELECT queries
- Returns `row_count` only for DML queries
- Serialises all MySQL-specific Python types (`Decimal`, `datetime`, `date`, `timedelta`, `bytes`) to JSON-safe equivalents

---

## Request Lifecycle (End-to-End)

```
1.  User types: "Show enterprise customers with active subscriptions"

2.  Frontend POSTs { "prompt": "..." } → FastAPI /generate-sql

3.  FastAPI calls run_agent(prompt, sessions, registry, gemini_client)

4.  Agent: HOP 1
    → Gemini receives prompt + system instruction + all tool declarations
    → Gemini responds: FUNCTION_CALL confluence_search("enterprise customer")

5.  Agent dispatches to Confluence MCP
    ← Confluence MCP returns: page excerpt defining enterprise customer

6.  Agent: HOP 2
    → Gemini receives Confluence result
    → Gemini responds: FUNCTION_CALL confluence_search("active subscription")

7.  Agent dispatches to Confluence MCP
    ← Confluence MCP returns: 3-condition definition of active subscription

8.  Agent: HOP 3
    → Gemini responds: FUNCTION_CALL list_tables()

9.  Agent dispatches to MySQL MCP
    ← MySQL MCP returns: [customers, subscriptions, plans, users, orders, events]

10. Agent: HOP 4
    → Gemini responds: FUNCTION_CALL describe_table("customers")
    Agent dispatches → MySQL MCP returns column definitions

11. Agent: HOP 5
    → Gemini responds: FUNCTION_CALL describe_table("subscriptions")
    Agent dispatches → MySQL MCP returns column definitions

12. Agent: HOP 6
    → Gemini responds: FUNCTION_CALL describe_table("plans")
    Agent dispatches → MySQL MCP returns column definitions

13. Agent: HOP 7
    → Gemini has all context — produces final TEXT response:
    {
      "sql": "SELECT c.id, c.company_name\nFROM customers c\n...",
      "sources": ["Confluence search: enterprise customer", ...],
      "warnings": []
    }

14. Agent parses JSON → returns { sql, sources, warnings } to FastAPI

15. FastAPI calls execute_sql(sql)
    → pymysql connects directly to MySQL
    → executes SELECT
    ← returns { columns: [...], rows: [[...], ...], row_count: N }

16. FastAPI returns GenerateSQLResponse to frontend

17. Frontend renders:
    - Confluence sources as green chips
    - SQL in syntax-highlighted code block
    - Result rows as interactive dataframe table
    - Warnings as amber chips
```

---

## Security Design

| Concern | How it is addressed |
|---|---|
| API keys in code | Never hardcoded — loaded exclusively from `.env` via `python-dotenv` |
| `.env` in version control | `.gitignore` explicitly excludes `.env` |
| SQL injection | The system generates SQL for the user to review; direct execution uses pymysql's parameterised cursor |
| MCP server access | Both MCP servers run as local subprocesses — they are not network-accessible |
| CORS | Restricted to localhost origins (Streamlit dev server) |
| Arbitrary SQL execution | Only the first statement is executed; multi-statement SQL is blocked by the extractor |

---

## Scalability Considerations

This is a single-process development tool, not a production-scale service. Key limitations:

- **Single worker:** uvicorn runs one async worker by default. The Gemini agent loop is async and non-blocking, so multiple concurrent requests are handled, but the MCP sessions are shared (no connection pooling).
- **MCP sessions are global:** Both MCP subprocess sessions live as singletons in `app_state`. Concurrent requests share these sessions. This works for low concurrency but would require session pooling for production.
- **pymysql connections:** A new connection is opened per request. For production, a connection pool (e.g. `aiomysql` with `asyncpg`-style pooling) should replace this.
