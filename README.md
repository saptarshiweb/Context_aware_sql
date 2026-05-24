# Context-Aware SQL Generator

An internal developer utility that generates semantically correct MySQL queries from plain-English prompts by automatically consulting Confluence documentation and inspecting live MySQL schemas — powered by Gemini and the Model Context Protocol (MCP).

## Architecture

```
Streamlit UI  →  FastAPI Orchestrator  →  Gemini LLM
                        │
              ┌─────────┴─────────┐
              ▼                   ▼
       MySQL MCP Server   Confluence MCP Server
  (schema introspection)  (business context lookup)
```

## Prerequisites

- Python 3.11+
- Node.js 18+ (for `npx` — MySQL MCP server)
- `uvx` / `uv` installed (for Confluence MCP server)
- A running MySQL instance
- A Gemini API key ([Get one free](https://aistudio.google.com/))
- A Confluence Cloud account with an API token

## Setup

### 1. Clone & install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure secrets

Copy the example env file and fill in your credentials:

```bash
cp .env.example .env
```

Edit `.env`:

```dotenv
GEMINI_API_KEY=your_gemini_api_key_here

MYSQL_CONNECTION_STRING=mysql://user:password@localhost:3306/yourdb

CONFLUENCE_URL=https://yourorg.atlassian.net
CONFLUENCE_USERNAME=you@yourorg.com
CONFLUENCE_API_TOKEN=your_confluence_api_token_here
```

> ⚠️ **Never commit `.env` to version control.** It is already listed in `.gitignore`.

### 3. Start the FastAPI backend

```bash
uvicorn backend.main:app --reload --port 8000
```

The server validates all required env vars on startup and will fail with a clear message if any are missing.

### 4. Start the Streamlit frontend

In a separate terminal:

```bash
streamlit run frontend/app.py
```

Open [http://localhost:8501](http://localhost:8501) in your browser.

## Usage

Type a plain-English prompt in the chat input, for example:

> *"Show me all enterprise customers who have an active subscription renewed in the last 30 days"*

The agent will:
1. Search Confluence for definitions of "enterprise customer" and "active subscription"
2. Introspect your MySQL schema to find relevant tables
3. Generate a commented SQL query that reflects both the schema and the business rules

## Project Structure

```
├── .env                    # Your secrets (gitignored)
├── .env.example            # Committed template
├── .gitignore
├── requirements.txt
├── README.md
├── backend/
│   ├── main.py             # FastAPI app + startup validation
│   ├── agent.py            # Multi-turn Gemini agent loop
│   ├── mcp_manager.py      # MCP subprocess lifecycle
│   ├── tool_registry.py    # MCP tools → Gemini FunctionDeclarations
│   └── models.py           # Pydantic request/response models
└── frontend/
    └── app.py              # Streamlit chat UI
```

## Configuration

| Env Var | Required | Description |
|---|---|---|
| `GEMINI_API_KEY` | ✅ | Google Gemini API key |
| `MYSQL_CONNECTION_STRING` | ✅ | Full MySQL DSN |
| `CONFLUENCE_URL` | ✅ | Your Atlassian base URL |
| `CONFLUENCE_USERNAME` | ✅ | Your Atlassian email |
| `CONFLUENCE_API_TOKEN` | ✅ | Confluence API token |

## Behaviour & Limits

- The agent loop is capped at **10 hops** to prevent runaway tool-call cycles.
- If Confluence returns no results, the agent proceeds with schema-only context and adds a `-- WARNING` comment to the SQL.
- MySQL MCP unavailable → HTTP 503 (no SQL generated without schema).
- Gemini API error → HTTP 502 (no partial SQL surfaced).

## Non-Goals (v1.0)

- Does **not** execute queries — generates them for your review.
- MySQL only (no PostgreSQL, BigQuery, etc.).
- Single-user local deployment only.
