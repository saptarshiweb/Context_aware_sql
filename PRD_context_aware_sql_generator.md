# Product Requirement Document (PRD)
## Context-Aware SQL Generator (MCP-Powered)

| Field | Details |
|---|---|
| **Project** | Context-Aware SQL Generator |
| **Author** | Backend Engineering / Intern Core |
| **Tech Stack** | FastAPI · Streamlit · Gemini API (user-provided) · Confluence API · MySQL (local) · MCP (Model Context Protocol) |
| **Version** | 1.0 |
| **Status** | Draft — Ready for Implementation |

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Problem Statement & User Persona](#2-problem-statement--user-persona)
3. [Goals & Non-Goals](#3-goals--non-goals)
4. [System Architecture](#4-system-architecture)
5. [Functional Requirements](#5-functional-requirements)
6. [Non-Functional Requirements](#6-non-functional-requirements)
7. [Environment & Configuration](#7-environment--configuration)
8. [Data Flow & Agent Loop](#8-data-flow--agent-loop)
9. [Error Handling & Graceful Degradation](#9-error-handling--graceful-degradation)
10. [Success Metrics](#10-success-metrics)
11. [Open Questions & Future Scope](#11-open-questions--future-scope)

---

## 1. Executive Summary

Developers, analysts, and product managers routinely struggle to write accurate SQL queries because database schemas almost never explain the *why* behind their structures. Critical business rules — like how an "active subscription" or "enterprise customer" is formally defined — live inside Confluence, while the physical data structures live inside MySQL. The gap between these two worlds forces engineers to context-switch constantly, risking queries that are syntactically valid but semantically wrong.

This project builds an **internal developer utility** that eliminates that gap. By wiring a Gemini-powered agent to both Confluence and MySQL via the **Model Context Protocol (MCP)**, a single plain-English prompt triggers automated documentation lookup, schema analysis, and SQL generation — producing business-aligned queries without manual cross-referencing.

For v1 (MVP) the user will provide a Gemini API key and a Confluence API key, and run a local MySQL instance. No cloud deployment is required for this phase.

---

## 2. Problem Statement & User Persona

**Primary Personas**

- Software Engineer (junior to mid-level)
- Intern / New Hire unfamiliar with the data model
- Data Analyst writing ad-hoc reports

**Core Pain Point**

Engineers currently must:
1. Manually search Confluence for architectural decisions and business-term definitions.
2. Map those business terms to physical MySQL tables and columns.
3. Hand-write complex JOINs that must respect unwritten business rules — with no guardrails if those rules are violated.

This process is slow, error-prone, and creates a steep onboarding curve for anyone new to the codebase.

---

## 3. Goals & Non-Goals

**Goals**

- Allow any team member to generate a correct, runnable SQL query from a plain-English prompt.
- Automatically pull relevant business context from Confluence before constructing any query.
- Automatically inspect MySQL schemas at query time — no manual schema documentation required.
- Surface a transparent, readable SQL output with inline comments where assumptions were made.

**Non-Goals (v1.0)**

- This tool does not *execute* queries on behalf of the user — it generates them for review.
- No support for non-MySQL databases (PostgreSQL, BigQuery, etc.) in this version.
- No user authentication or multi-tenancy — single-user local deployment only.
- No cloud deployment for v1 — the app runs locally on the developer laptop.
- No query history, versioning, or saved query library.

---

## 4. System Architecture

The application separates concerns across three tiers: a Streamlit UI, a FastAPI orchestration layer, and external data sources accessed via MCP.

```
┌─────────────────────────────────────────────────────────────┐
│                        Streamlit UI                         │
│    Natural language input ──► Rendered SQL output           │
└──────────────────────────────┬──────────────────────────────┘
                               │  HTTP POST /generate-sql
                               ▼
┌─────────────────────────────────────────────────────────────┐
│                   FastAPI Orchestrator                       │
│                                                             │
│  • Spawns MCP server sub-processes via stdio                │
│  • Translates MCP tool schemas → Gemini FunctionDeclarations│
│  • Runs multi-turn Gemini agent loop                        │
│  • Routes tool calls between Gemini ↔ MCP sessions          │
└────────────────┬────────────────────────────┬───────────────┘
                 │ MCP (stdio)                │ Gemini API
                 ▼                            ▼
┌───────────────────────────┐   ┌───────────────────────────┐
│        MCP Servers        │   │        Gemini LLM          │
│                           │   │                           │
│  mysql  ──► schema tools  │   │  gemini-1.5-pro            │
│  atlassian ──► confluence │   │  gemini-2.5-pro            │
│              search tools │   │                           │
└───────────────────────────┘   └───────────────────────────┘
```

**Component Responsibilities**

| Component | Package / Tool | Role |
|---|---|---|
| UI Layer | Streamlit | Captures user prompt, shows spinner, renders SQL output |
| Orchestrator | FastAPI + AsyncIO | Manages MCP lifecycle, Gemini function calling loop |
| MySQL MCP Server | `@liangshanli/mcp-server-mysql` (npx) | Exposes schema introspection tools |
| Confluence MCP Server | `mcp-atlassian` (uvx) | Exposes Confluence search & page-fetch tools |
| LLM | Gemini 1.5 Pro / 2.5 Pro | Drives reasoning, tool selection, SQL generation |

---

## 5. Functional Requirements

### 5.1 UI Layer (Streamlit)

| ID | Requirement |
|---|---|
| FR-1.1 | Provide a clean input field (`st.chat_input` or `st.text_input`) for natural-language prompts. |
| FR-1.2 | Show a visible loading spinner while the agent is running. |
| FR-1.3 | Render the final SQL in a read-only, syntax-highlighted code block: `st.code(..., language="sql")`. |
| FR-1.4 | Display a brief plain-English summary above the SQL block explaining what the query does and what Confluence sources were referenced. |

### 5.2 API Orchestrator (FastAPI)

| ID | Requirement |
|---|---|
| FR-2.1 | Expose a single `POST /generate-sql` endpoint accepting a JSON body: `{ "prompt": "<user query>" }`. |
| FR-2.2 | Manage the full async lifecycle of MCP sub-processes: spawn on startup, tear down gracefully on shutdown or error. |
| FR-2.3 | At initialization, introspect available MCP tools and dynamically build Gemini `FunctionDeclaration` objects — no hardcoded tool definitions. |
| FR-2.4 | Implement a `while`-loop agent runner: detect `function_call` responses from Gemini, dispatch to the correct MCP server, inject the `tool_result` back into conversation history, and continue until Gemini returns a final text response. |
| FR-2.5 | Return a structured JSON response: `{ "sql": "...", "sources": [...], "warnings": [...] }`. |

### 5.3 MCP Server Integrations

**FR-3.1 — Confluence (Atlassian MCP)**

- Launch via: `uvx mcp-atlassian`
- Credentials supplied via environment variables (see §7).
- Must expose at minimum: `confluence_search`, `confluence_get_page`.
- The agent must issue a Confluence search *before* querying schemas when the prompt contains business terminology.

**FR-3.2 — MySQL (liangshanli MCP)**

- Launch via: `npx -y @liangshanli/mcp-server-mysql`
- Connection string supplied via environment variable.
- Must expose at minimum: table listing, column/type introspection, and index information.
- Schema data must be passed to Gemini as context during SQL construction.

---

## 6. Non-Functional Requirements

| Category | Requirement |
|---|---|
| **Security** | No credentials hardcoded anywhere. All secrets loaded exclusively from `.env` via `python-dotenv`. `.env` must be listed in `.gitignore`. |
| **Performance** | All I/O — MCP calls, Gemini API calls — must use `async/await`. Target < 15 s end-to-end for typical single-entity queries. |
| **Reliability** | Agent loop must enforce a maximum iteration cap (e.g., 10 hops) to prevent runaway tool-call cycles. |
| **Observability** | Each tool call and result must be logged (tool name, input, truncated output, latency). Structured JSON logging preferred. |
| **Portability** | Must run on a single developer laptop. No cloud infrastructure required for v1.0. |
| **Code Quality** | Typed function signatures throughout. MCP tool routing and Gemini loop logic must live in separate, independently testable modules. |

---

## 7. Environment & Configuration

All secrets and connection parameters are managed via a local `.env` file. A `.env.example` must be committed to the repo.

```dotenv
# Gemini
GEMINI_API_KEY=

# MySQL
MYSQL_CONNECTION_STRING=mysql://user:password@localhost:3306/dbname

# Atlassian / Confluence
CONFLUENCE_URL=https://yourorg.atlassian.net
CONFLUENCE_USERNAME=you@yourorg.com
CONFLUENCE_API_TOKEN=
```

---

## 8. Data Flow & Agent Loop

The following sequence describes a full successful request:

```
User Prompt
    │
    ▼
POST /generate-sql
    │
    ├─► [Gemini] "What business concepts are in this prompt?"
    │         └─► function_call: confluence_search(query="...")
    │
    ├─► [Confluence MCP] Returns matching page excerpts
    │         └─► tool_result injected into Gemini history
    │
    ├─► [Gemini] "Which tables are relevant? Let me check the schema."
    │         └─► function_call: list_tables() / describe_table("orders")
    │
    ├─► [MySQL MCP] Returns table/column definitions
    │         └─► tool_result injected into Gemini history
    │
    └─► [Gemini] Generates final SQL using business context + schema
            └─► Returns: { sql, sources, warnings }
```

**Loop termination conditions:**
- Gemini returns a plain text response (no `function_call`) → success.
- Iteration count exceeds cap → return partial result with a `MAX_HOPS_EXCEEDED` warning.
- MCP server error → log, inject error context, allow Gemini one retry before surfacing a user-facing error.

---

## 9. Error Handling & Graceful Degradation

| Scenario | Behaviour |
|---|---|
| Confluence search returns no results | Agent continues using schema context only. SQL output includes a comment: `-- WARNING: No Confluence documentation found for this query. Assumptions may be incorrect.` |
| MySQL MCP unavailable | Return HTTP 503 with a clear error message. Do not generate SQL without schema context. |
| Gemini API error / timeout | Return HTTP 502. Log the full error. No partial SQL surfaced to the user. |
| Agent loop cap reached | Return best available SQL with a `-- WARNING: Agent loop capped at N iterations. Review query carefully.` comment. |
| Missing `.env` keys | FastAPI startup should validate required env vars and fail fast with a descriptive error before accepting any requests. |

---

## 10. Success Metrics

| Metric | Target |
|---|---|
| **First-run accuracy** | Generated SQL executes against the local MySQL instance without errors on the first attempt, for at least 80% of test prompts. |
| **Zero-knowledge usability** | A user with no knowledge of the underlying schema can retrieve correct records using only business terminology from Confluence. |
| **Latency** | ≤ 15 seconds end-to-end for queries requiring ≤ 3 tool calls. |
| **Confluence hit rate** | For prompts containing known business terms, the agent successfully finds a relevant Confluence page in ≥ 90% of cases. |

---

## 11. Open Questions & Future Scope

**Open Questions (to resolve before implementation)**

- Which Gemini model version will be used in production — `gemini-1.5-pro` or `gemini-2.5-pro`? What are the cost implications per query?
- Should the Confluence MCP server be scoped to specific spaces, or search org-wide?
- What is the maximum acceptable SQL length before the UI truncates or paginates the output?

**Future Scope (v2.0+)**

- Query execution mode: run the generated SQL directly with a single confirmation click.
- Query history panel: persist and revisit previous generations within a session.
- Multi-database support: PostgreSQL, BigQuery adapters via additional MCP servers.
- Feedback loop: thumbs-up/down on generated SQL to fine-tune future prompts.
- Slack bot interface: trigger SQL generation from a Slack slash command.
