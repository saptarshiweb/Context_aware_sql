# 05 — API Reference

The FastAPI backend exposes two HTTP endpoints. Interactive documentation (Swagger UI) is available at `http://localhost:8000/docs` when the backend is running.

---

## Base URL

```
http://localhost:8000
```

---

## Endpoints

---

### `GET /health`

Health check endpoint. Returns the current status of all subsystems.

**Tags:** `ops`  
**Authentication:** None

#### Response `200 OK`

```json
{
  "status": "ok",
  "tools_registered": "12",
  "mysql_mcp": "up",
  "confluence_mcp": "up",
  "gemini_model": "gemini-2.5-flash"
}
```

#### Response Fields

| Field | Type | Description |
|---|---|---|
| `status` | `string` | Always `"ok"` when the backend is reachable |
| `tools_registered` | `string` | Number of MCP tools registered as Gemini functions |
| `mysql_mcp` | `string` | `"up"` or `"down"` |
| `confluence_mcp` | `string` | `"up"` or `"down"` — `"down"` is non-fatal; schema-only mode is active |
| `gemini_model` | `string` | Active model name (e.g. `gemini-2.5-flash`) |

#### Example (curl)
```bash
curl http://localhost:8000/health
```

---

### `POST /generate-sql`

Main endpoint. Accepts a natural-language prompt, runs the Gemini agent loop to generate SQL, executes it, and returns the full result.

**Tags:** `sql`  
**Authentication:** None  
**Content-Type:** `application/json`  
**Timeout:** Allow at least 120 seconds (multi-hop agent can take 30–90 seconds)

#### Request Body

```json
{
  "prompt": "Show all enterprise customers with an active subscription"
}
```

| Field | Type | Required | Constraints |
|---|---|---|---|
| `prompt` | `string` | Yes | `min_length=1` |

#### Response `200 OK` — `GenerateSQLResponse`

```json
{
  "sql": "-- Enterprise customers per Confluence definition (plans.tier = 'enterprise')\n-- Active subscription per Confluence: status='active' AND end_date >= CURDATE() AND past trial\nSELECT\n    c.id,\n    c.company_name,\n    c.country,\n    p.name AS plan_name,\n    s.mrr,\n    s.end_date\nFROM customers c\nJOIN subscriptions s ON s.customer_id = c.id\nJOIN plans p ON p.id = s.plan_id\nWHERE\n    p.tier = 'enterprise'\n    AND s.status = 'active'\n    AND s.end_date >= CURDATE()\n    AND (s.trial_end IS NULL OR s.trial_end < CURDATE())\nORDER BY s.mrr DESC;",

  "sources": [
    "Confluence search: enterprise customer",
    "Confluence search: active subscription"
  ],

  "warnings": [],

  "result": {
    "columns": ["id", "company_name", "country", "plan_name", "mrr", "end_date"],
    "rows": [
      [2, "Globex Solutions", "UK", "Enterprise+", 2499.0, "2026-06-09"],
      [6, "Wayne Enterprises", "US", "Enterprise+", 2499.0, "2026-06-19"],
      [1, "Acme Corp", "US", "Enterprise", 999.0, "2026-05-31"],
      [5, "Stark Industries", "US", "Enterprise", 999.0, "2026-05-23"]
    ],
    "row_count": 4,
    "execution_error": null
  }
}
```

#### Response Fields

| Field | Type | Description |
|---|---|---|
| `sql` | `string` | The generated SQL query with inline `--` comments |
| `sources` | `string[]` | Confluence pages/searches that informed business logic |
| `warnings` | `string[]` | Non-fatal caveats (e.g. missing Confluence docs, loop cap hit) |
| `result` | `QueryResult \| null` | SQL execution result. `null` only if the SQL string was empty |

#### `QueryResult` object

| Field | Type | Description |
|---|---|---|
| `columns` | `string[]` | Column names. Empty for DML statements |
| `rows` | `any[][]` | Row data as nested arrays. Empty for DML |
| `row_count` | `integer` | Rows returned (SELECT) or rows affected (DML) |
| `execution_error` | `string \| null` | Error message if execution failed. SQL is still returned |

#### Response `503 Service Unavailable`

Returned when the MySQL MCP server is down or the application is still initialising.

```json
{
  "detail": "MySQL MCP server is unavailable. Cannot generate SQL without schema context."
}
```

#### Response `502 Bad Gateway`

Returned when the Gemini API returns an unrecoverable error (after all retry attempts are exhausted).

```json
{
  "detail": "Gemini API error: 429 RESOURCE_EXHAUSTED. ..."
}
```

#### Example (curl)
```bash
curl -X POST http://localhost:8000/generate-sql \
  -H "Content-Type: application/json" \
  -d '{"prompt": "What is the total MRR from active subscriptions?"}'
```

#### Example (Python httpx)
```python
import httpx

resp = httpx.post(
    "http://localhost:8000/generate-sql",
    json={"prompt": "Show all churned customers"},
    timeout=120,
)
data = resp.json()
print(data["sql"])
print(data["result"]["rows"])
```

---

## CORS Policy

The backend accepts requests from all origins (`*`) during development. This allows the Streamlit frontend running on `localhost:8501` to call the FastAPI backend on `localhost:8000` without CORS errors.

For production deployments, restrict `allow_origins` to the specific frontend origin.

---

## Interactive Documentation

When the backend is running, the following URLs are available:

| URL | Description |
|---|---|
| `http://localhost:8000/docs` | Swagger UI — interactive API explorer |
| `http://localhost:8000/redoc` | ReDoc — alternative documentation viewer |
| `http://localhost:8000/openapi.json` | Raw OpenAPI 3.1 schema |
