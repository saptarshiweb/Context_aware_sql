# 07 — The Gemini Agent Loop

This document provides a deep technical explanation of how the multi-turn Gemini agent loop works — the core intelligence of the system.

---

## What Is an Agent Loop?

A standard LLM call is stateless: you send a prompt, you get a response, done.

An **agent loop** is different. It is a structured conversation where the model can:
1. Decide it needs more information
2. Call a tool (function) to get that information
3. Receive the tool's result
4. Continue reasoning with the new information
5. Repeat until it has enough context to give a final answer

This loop is what transforms Gemini from a text generator into an intelligent SQL-writing assistant that actively gathers its own context.

---

## The Loop in Code (`agent.py`)

```python
for hop in range(1, MAX_HOPS + 1):

    # 1. Ask Gemini (with full conversation history)
    response = await _generate_with_retry(
        client, model, contents, config, hop
    )

    # 2. Check what Gemini wants to do
    function_call_parts = [p for p in parts if p.function_call is not None]

    # 3a. No function calls → Gemini is done → break
    if not function_call_parts:
        final_text = response.text
        break

    # 3b. Gemini wants to call tools → dispatch each one
    for part in function_call_parts:
        result = await call_tool(sessions, server_name, tool_name, tool_args)
        # build FunctionResponse part with result

    # 4. Add tool results to conversation history → loop again
    contents.append(Content(role="user", parts=tool_response_parts))
```

---

## Conversation History Structure

The `contents` list is the full conversation history. It grows with each hop. This is what Gemini sees on each call:

```
Hop 1 input:
  [User]: "Show enterprise customers with active subscriptions"

Hop 2 input (after Confluence search):
  [User]:   "Show enterprise customers with active subscriptions"
  [Model]:  function_call(confluence_search, {"query": "enterprise customer"})
  [User]:   function_response(confluence_search, {"result": "Enterprise customer = plans.tier = 'enterprise' ..."})

Hop 3 input (after second Confluence search):
  [User]:   "Show enterprise customers with active subscriptions"
  [Model]:  function_call(confluence_search, {"query": "enterprise customer"})
  [User]:   function_response(...)
  [Model]:  function_call(confluence_search, {"query": "active subscription"})
  [User]:   function_response(confluence_search, {"result": "Active subscription = status='active' AND end_date >= ..."})

... continues growing until Gemini produces text
```

Note that `function_response` parts use `role="user"` — this is how the Gemini API expects tool results to be injected, as if the user is providing the information.

---

## Tool Declaration and Routing

### How Tools Are Declared to Gemini

At the start of each agent run, all registered tools are packaged into a `GenerateContentConfig`:

```python
config = GenerateContentConfig(
    system_instruction=SYSTEM_INSTRUCTION,
    tools=[Tool(function_declarations=registry.declarations)],
    tool_config=ToolConfig(
        function_calling_config=FunctionCallingConfig(mode="AUTO")
    ),
)
```

`mode="AUTO"` means Gemini decides autonomously whether to call a tool or produce a final text response. The alternative modes (`ANY`, `NONE`) would force or prevent tool calls respectively.

### How Gemini Chooses Which Tool to Call

Gemini sees the `name` and `description` of every registered tool. The system instruction also tells it:
- Call Confluence tools first (for business context)
- Then call MySQL tools (for schema structure)

Gemini learns which tool does what from the descriptions that the MCP servers provide when listing their tools. These descriptions are converted verbatim into `FunctionDeclaration.description` fields.

### How Tool Results Are Routed Back

The `ToolRegistry.dispatch_map` maps each tool name to its server:
```python
{
    "list_tables": "mysql",
    "describe_table": "mysql",
    "get_database_info": "mysql",
    "confluence_search": "confluence",
    "confluence_get_page": "confluence",
    ...
}
```

When the agent sees `function_call.name = "describe_table"`, it looks up `"mysql"` in the dispatch map and calls `sessions.mysql.call_tool("describe_table", args)`.

---

## System Instruction in Detail

The system instruction is sent with every hop (as part of `GenerateContentConfig.system_instruction`). It does four things:

### 1. Defines the role
```
You are an expert MySQL query writer with deep knowledge of business context.
```
This establishes the persona and sets the expectation of expertise.

### 2. Mandates the workflow
```
1. ALWAYS search Confluence first to understand business terminology.
2. Inspect the MySQL schema to understand the data model.
3. Generate a correct, runnable MySQL SQL query.
```
This is critical — without the explicit ordering, Gemini might skip Confluence and write SQL based only on schema, missing business-rule nuances.

### 3. Specifies the output format
```
Output format (respond with ONLY this JSON, no markdown fences):
{
  "sql": "...",
  "sources": [...],
  "warnings": [...]
}
```
The instruction for "no markdown fences" is important because Gemini frequently wraps JSON in ` ```json ``` ` blocks. The `_parse_agent_output` function strips these as a fallback, but instructing the model not to add them reduces post-processing.

### 4. Defines fallback behaviours
```
- If Confluence returns nothing: add warning "No Confluence documentation found..."
- If schema gap: add warning explaining assumption
- Add -- SQL comments wherever assumptions are made
```
These instructions produce self-documenting SQL and make assumptions explicit to the user.

---

## Retry Logic (`_generate_with_retry`)

The Gemini API can return `429 RESOURCE_EXHAUSTED` errors, especially on free-tier API keys. The retry function handles this gracefully:

```
attempt 1 → 429 error → wait 2s (or retryDelay from error, whichever is longer)
attempt 2 → 429 error → wait 4s
attempt 3 → 429 error → wait 8s
attempt 4 → 429 error → wait 16s
attempt 5 → raises RuntimeError (retries exhausted)
```

**Key detail:** The Gemini API error body often contains a `retryDelay` field specifying how many seconds to wait. The function extracts this with a regex and uses `max(backoff_delay, suggested_delay)` — so it always waits at least as long as Google recommends, but may wait longer if the exponential backoff is larger.

For non-429 errors (e.g. invalid API key, model not found, network error), the function raises immediately without retrying.

---

## Output Parsing (`_parse_agent_output`)

The agent's final text response is expected to be a raw JSON string. The parser:

1. **Strips markdown fences** — removes ` ```json ``` ` if present (regex on first/last lines)
2. **`json.loads()`** — attempts to parse
3. **Extracts fields** — `sql`, `sources`, `warnings` from the parsed dict
4. **Merges with runtime sources/warnings** — the Python layer tracks Confluence search queries independently; these are merged with whatever the model reported
5. **De-duplicates** — uses `dict.fromkeys()` to remove duplicates while preserving order

**Fallback:** If JSON parsing fails (e.g. model produced a SQL statement directly despite instructions), the entire raw text is treated as the SQL. A warning is added noting the format non-compliance.

---

## Hop Cap and Edge Cases

### Hop cap (MAX_HOPS = 10)
If the model has not produced a final text response by hop 10, the `for` loop's `else` branch executes:
```python
else:
    warnings.append("Agent loop capped at 10 iterations. Review query carefully.")
    final_text = final_text or ""
```
This prevents infinite loops in pathological cases (e.g. model keeps calling tools without converging).

In practice, most queries complete in 3–7 hops:
- 1–2 hops: Confluence searches
- 1–2 hops: MySQL schema introspection (`list_tables`, 1–3 `describe_table` calls)
- 1 hop: final SQL generation

### Empty function_call args
If Gemini returns a function call with no arguments (`fc.args` is empty or None), the agent defaults to `{}`:
```python
tool_args = dict(fc.args) if fc.args else {}
```

### Tool call failures
If a tool call raises an exception (e.g. Confluence MCP is down mid-session), the error is captured:
```python
except (ValueError, RuntimeError) as exc:
    result_text = f"ERROR: {exc}"
    warnings.append(str(exc))
```
The agent continues with an error string injected as the tool result. Gemini typically handles this gracefully by noting the tool failure and proceeding with whatever other information it has.

### Confluence source tracking
Every time Gemini calls a Confluence tool, the Python layer records the search query:
```python
if server_name == "confluence":
    query_val = tool_args.get("query") or tool_args.get("title") or ""
    if query_val:
        sources.append(f"Confluence search: {query_val}")
```
This gives the user visibility into what business terms the agent looked up, even if the final SQL doesn't explicitly mention them.

---

## Real Trace Example

For the prompt `"What is the total MRR from active subscriptions?"`:

```
HOP 1
  Gemini → FUNCTION_CALL: confluence_search({"query": "MRR active subscription"})

HOP 2
  Confluence result: "MRR = sum of mrr column from subscriptions where status='active' 
                      AND end_date >= CURDATE() AND past trial"
  Gemini → FUNCTION_CALL: list_tables()

HOP 3
  MySQL result: ["plans","customers","subscriptions","users","orders","events"]
  Gemini → FUNCTION_CALL: describe_table({"table_name": "subscriptions"})

HOP 4
  MySQL result: [id INT, customer_id INT, plan_id INT, status ENUM, start_date DATE,
                 end_date DATE, trial_end DATE, seats_used INT, mrr DECIMAL, renewed_at DATETIME]
  Gemini → TEXT response:
  {
    "sql": "SELECT SUM(s.mrr) AS total_mrr\nFROM subscriptions s\nWHERE\n  s.status = 'active'\n  AND s.end_date >= CURDATE()\n  AND (s.trial_end IS NULL OR s.trial_end < CURDATE());",
    "sources": ["SaaS Platform — Data & Business Definitions"],
    "warnings": []
  }

EXECUTION
  pymysql → SELECT SUM(s.mrr) AS total_mrr FROM subscriptions s WHERE ...
  Result: [["total_mrr"], [[4795.0]], row_count=1]
```

Total hops: 4. Total latency: ~15–30 seconds (depending on Gemini response time).
