# Complete Setup & Run Instructions
## Context-Aware SQL Generator

---

## Prerequisites Checklist

Before you begin, confirm you have all of the following:

| Requirement | How to check |
|---|---|
| Python 3.11+ | `python --version` |
| Node.js 18+ | `node --version` |
| `npx` (comes with Node) | `npx --version` |
| `uvx` / `uv` | `uvx --version` (install: `pip install uv`) |
| MySQL running locally | `mysql -u root -p -e "SELECT 1"` |
| `.env` file filled in | Open `.env` — all 5 values must be non-empty |

---

## Step 1 — Set Up the MySQL Database

Run the included SQL script to create the sample database and seed it with realistic data:

```powershell
# From the project root
mysql -u root -p < sample_db.sql
```

You will be prompted for your MySQL root password. After it runs, you should see:

```
saas_db created and seeded successfully.
```

**Then update your `.env`** with the actual connection string:

```dotenv
MYSQL_CONNECTION_STRING=mysql://root:YOUR_PASSWORD@localhost:3306/saas_db
```

Replace `root` and `YOUR_PASSWORD` with your actual MySQL username and password.

### Verify the database loaded correctly

```sql
-- Run in MySQL client
USE saas_db;
SHOW TABLES;
SELECT COUNT(*) FROM customers;   -- should be 10
SELECT COUNT(*) FROM subscriptions; -- should be 10
```

---

## Step 2 — Create the Confluence Page

The agent searches Confluence for business definitions before writing SQL.
You need to create **one page** in your Confluence space with the exact content from `confluence_page_content.md`.

### 2a. Open Confluence

Go to: **https://yourorg.atlassian.net/wiki**

### 2b. Create a new page

1. Click **Spaces** → pick any space (e.g. your personal space or create one called **"Engineering Wiki"**)
2. Click **Create** (the blue button, top-left)
3. Choose a **Blank page** template

### 2c. Set the title

Type this exact title:
```
SaaS Platform — Data & Business Definitions
```

### 2d. Paste the content

1. Open `confluence_page_content.md` from the project folder
2. Copy **all** its contents
3. In Confluence, click the body area and paste (`Ctrl+V`)

> **Tip:** Confluence will auto-convert the Markdown headings, tables, and code blocks if you paste into the editor. If the formatting looks off, use the `/` command to insert a **Markdown** macro and paste inside it, OR use the **Confluence editor toolbar** to reformat.

### 2e. Publish the page

Click the blue **Publish** button (top-right). The page is now searchable via the Confluence API.

### 2f. Note the Space Key

After publishing, look at the URL:
```
https://yourorg.atlassian.net/wiki/spaces/SPACEKEY/pages/12345678/...
```
The `SPACEKEY` is the part after `/spaces/`. Keep note of it — it's useful if you want to restrict the MCP server search to your specific space later.

---

## Step 3 — Configure `.env`

Your `.env` file should look exactly like this (with real values):

```dotenv
# Gemini
GEMINI_API_KEY=AIza...

# MySQL
MYSQL_CONNECTION_STRING=mysql://root:yourpassword@localhost:3306/saas_db

# Atlassian / Confluence
CONFLUENCE_URL=https://yourorg.atlassian.net/wiki
CONFLUENCE_USERNAME=you@yourorg.com
CONFLUENCE_API_TOKEN=ATATT3x...
```

> ⚠️ The `CONFLUENCE_URL` should end at `/wiki` — do NOT add `/rest/api` or a trailing slash.

---

## Step 4 — Install `uvx` (for Confluence MCP)

The Confluence MCP server is launched via `uvx`. If you don't have it yet:

```powershell
pip install uv
```

Verify:
```powershell
uvx --version
```

---

## Step 5 — Start the FastAPI Backend

Open a **PowerShell terminal** in the project root and run:

```powershell
.venv\Scripts\uvicorn backend.main:app --reload --port 8000
```

### What to expect on startup

You should see JSON log lines like these (order may vary):

```
{"asctime": "...", "levelname": "INFO", "message": "Gemini client initialised. Model: gemini-2.0-flash"}
{"asctime": "...", "levelname": "INFO", "message": "Starting MCP servers..."}
{"asctime": "...", "levelname": "INFO", "message": "MySQL MCP server started successfully."}
{"asctime": "...", "levelname": "INFO", "message": "Confluence MCP server started successfully."}
{"asctime": "...", "levelname": "INFO", "message": "Tool registry built: 12 tools registered ..."}
{"asctime": "...", "levelname": "INFO", "message": "Application ready. 12 tools registered."}
```

### If MySQL MCP fails to start
- Check that `npx` is in your PATH: `npx --version`
- Check your `MYSQL_CONNECTION_STRING` is correct
- Try connecting manually: `mysql -u root -p saas_db`

### If Confluence MCP fails to start
- The server will log a WARNING but **will NOT crash** — it falls back to schema-only mode
- Check that `uvx` is installed: `uvx --version`
- Verify your `CONFLUENCE_API_TOKEN` is valid (go to Atlassian → Account Settings → Security → API tokens)

### Verify the backend is healthy

```powershell
# In a separate terminal
curl http://localhost:8000/health
```

Expected response:
```json
{
  "status": "ok",
  "tools_registered": "12",
  "mysql_mcp": "up",
  "confluence_mcp": "up",
  "gemini_model": "gemini-2.0-flash"
}
```

---

## Step 6 — Start the Streamlit Frontend

Open a **second PowerShell terminal** in the project root:

```powershell
.venv\Scripts\streamlit run frontend/app.py
```

Streamlit will print a URL — open it in your browser:
```
  Local URL: http://localhost:8501
```

---

## Step 7 — Test With Sample Prompts

Once both servers are running, try these prompts in the Streamlit chat:

### Basic prompts (test schema introspection)
```
List all tables in the database
```
```
Show me all customers and their current subscription plan
```

### Business-term prompts (test Confluence lookup)
```
Show all enterprise customers with an active subscription
```
```
What is the total MRR from active subscriptions?
```
```
List all customers whose subscription was renewed in the last 30 days
```
```
Find all churned customers and their last subscription plan
```
```
Show me all past-due accounts and their MRR at risk
```

### Revenue prompts
```
Calculate net recognised revenue from orders, excluding refunds
```
```
Which enterprise customers have placed paid orders this year?
```

### User / engagement prompts
```
Show all dormant users (no login in 30 days) grouped by customer
```
```
Which customers are over their seat limit?
```

---

## Architecture Recap

```
You type a prompt
        │
        ▼
[Streamlit :8501]
   POST /generate-sql
        │
        ▼
[FastAPI :8000]
   ├── Confluence MCP (uvx mcp-atlassian)
   │      └── searches your Confluence page for business definitions
   ├── MySQL MCP (npx @liangshanli/mcp-server-mysql)
   │      └── introspects saas_db tables live
   └── Gemini (gemini-2.0-flash)
          └── reasons across both → returns commented SQL
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `Missing required environment variables` | Open `.env` and make sure all 5 keys have values |
| `MySQL MCP server failed to start` | Check `MYSQL_CONNECTION_STRING` format: `mysql://user:pass@host:3306/dbname` |
| `Confluence MCP failed` (warning, not crash) | Check `uvx` is installed; check API token is valid |
| `502 Bad Gateway` from frontend | Gemini API key is wrong or quota exceeded |
| `503 Service Unavailable` | MySQL MCP is down — restart the backend |
| Streamlit shows `Could not connect to the backend` | FastAPI server isn't running — start it first |
| SQL generated without Confluence context | Confluence MCP failed at startup; check backend logs |

---

## Changing the Gemini Model

Add this to your `.env` to switch models:

```dotenv
GEMINI_MODEL=gemini-2.5-pro
```

Supported values: `gemini-2.0-flash` (default, fast), `gemini-2.5-pro` (slower, more accurate for complex schemas).

---

## File Reference

| File | Purpose |
|---|---|
| `.env` | Your secrets — never commit this |
| `sample_db.sql` | Run once to create & seed `saas_db` |
| `confluence_page_content.md` | Copy-paste this into your Confluence page |
| `backend/main.py` | FastAPI server entry point |
| `backend/agent.py` | Gemini multi-turn agent loop |
| `backend/mcp_manager.py` | MCP subprocess manager |
| `backend/tool_registry.py` | MCP → Gemini tool conversion |
| `frontend/app.py` | Streamlit chat UI |
