"""
Multi-turn Gemini agent loop for SQL generation.

Uses the current `google-genai` SDK (google.genai) with async support.

The agent:
1. Sends the user prompt (with a SQL-expert system instruction) to Gemini.
2. Detects ``function_call`` parts in the response.
3. Dispatches each call to the appropriate MCP server.
4. Injects ``tool_result`` parts back into the conversation history.
5. Repeats until Gemini returns a plain text response OR the hop cap is hit.

Returns a structured dict: { sql, sources, warnings }.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import Any

from google import genai
from google.genai import types as genai_types

from backend.mcp_manager import MCPSessions, call_tool
from backend.tool_registry import ToolRegistry

logger = logging.getLogger(__name__)

MAX_HOPS: int = 10

# Retry config for Gemini 429 / transient errors
_MAX_RETRIES: int = 4
_RETRY_BASE_DELAY: float = 2.0   # seconds (doubles each attempt)

SYSTEM_INSTRUCTION = """You are an expert MySQL query writer with deep knowledge of business context.

Your job is to:
1. ALWAYS search Confluence first to understand business terminology in the user's prompt.
2. Inspect the MySQL schema (list tables, describe relevant tables) to understand the data model.
3. Generate a correct, runnable MySQL SQL query that satisfies the user's request.

Output format — respond with ONLY a valid JSON object, no markdown fences, no extra text:
{
  "sql": "-- comment\\nSELECT ...\\nFROM ...",
  "sources": ["Confluence page title or URL you referenced"],
  "warnings": ["Any assumption or caveat worth flagging to the user"]
}

CRITICAL JSON RULES:
- The value of "sql" MUST be a single JSON string on ONE logical line.
- Represent newlines inside the SQL string as the two-character sequence \\n (backslash + n), NOT as actual newline characters.
- Valid example:  "sql": "SELECT id\\nFROM orders\\nWHERE status = 'paid'"
- Invalid example: "sql": "SELECT id\n  FROM orders"  ← actual newline breaks JSON
- Do NOT wrap the JSON in ```json``` fences.
- Do NOT include any text before or after the JSON object.

Other rules:
- Add inline SQL comments (-- ) wherever you made an assumption.
- If Confluence returns nothing relevant, add this warning: "No Confluence documentation found for this query. Assumptions may be incorrect."
- If you hit a schema gap, add a warning explaining what you assumed.
"""


async def run_agent(
    prompt: str,
    sessions: MCPSessions,
    registry: ToolRegistry,
    gemini_client: genai.Client,
    gemini_model_name: str = "gemini-2.5-flash",
) -> dict[str, Any]:
    """
    Execute the multi-turn Gemini agent loop.

    Args:
        prompt:            The user's natural-language query.
        sessions:          Live MCP sessions container.
        registry:          Pre-built tool registry with Gemini declarations.
        gemini_client:     Configured google.genai.Client instance.
        gemini_model_name: Which Gemini model to use.

    Returns:
        Dict with keys: ``sql``, ``sources``, ``warnings``.

    Raises:
        RuntimeError: On unrecoverable Gemini API errors.
    """
    warnings: list[str] = []
    sources: list[str] = []

    # ── Build tools config ─────────────────────────────────────────────────
    tools = (
        [genai_types.Tool(function_declarations=registry.declarations)]
        if registry.declarations
        else []
    )

    config = genai_types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        tools=tools,
        tool_config=genai_types.ToolConfig(
            function_calling_config=genai_types.FunctionCallingConfig(
                mode="AUTO",
            )
        ),
    )

    # ── Seed conversation history ──────────────────────────────────────────
    contents: list[genai_types.Content] = [
        genai_types.Content(
            role="user",
            parts=[genai_types.Part(text=prompt)],
        )
    ]

    final_text: str | None = None

    for hop in range(1, MAX_HOPS + 1):
        logger.info("Agent hop %d/%d", hop, MAX_HOPS)

        # ── Send to Gemini (with 429 retry + backoff) ──────────────────────
        t0 = time.perf_counter()
        response = await _generate_with_retry(
            gemini_client, gemini_model_name, contents, config, hop
        )

        latency_ms = (time.perf_counter() - t0) * 1000
        logger.info("Gemini responded in %.0f ms (hop %d)", latency_ms, hop)

        # Append model response to conversation
        if response.candidates:
            contents.append(response.candidates[0].content)

        # ── Inspect parts ──────────────────────────────────────────────────
        candidate = response.candidates[0]
        parts = candidate.content.parts if candidate.content else []

        function_call_parts = [
            p for p in parts if p.function_call is not None
        ]

        if not function_call_parts:
            # No tool calls → final text response
            final_text = response.text
            logger.info("Agent reached final text response on hop %d.", hop)
            break

        # ── Dispatch tool calls ────────────────────────────────────────────
        tool_response_parts: list[genai_types.Part] = []

        for part in function_call_parts:
            fc = part.function_call
            tool_name = fc.name
            tool_args = dict(fc.args) if fc.args else {}
            server_name = registry.dispatch_map.get(tool_name, "unknown")

            logger.info(
                "Tool call: server=%r  tool=%r  args=%s",
                server_name,
                tool_name,
                json.dumps(tool_args, default=str)[:300],
            )

            # Track Confluence sources
            if server_name == "confluence":
                query_val = tool_args.get("query") or tool_args.get("title") or ""
                if query_val:
                    sources.append(f"Confluence search: {query_val}")

            t_tool = time.perf_counter()
            try:
                result = await call_tool(sessions, server_name, tool_name, tool_args)
                result_text = _flatten_mcp_content(
                    result.content if hasattr(result, "content") else result
                )
            except (ValueError, RuntimeError) as exc:
                result_text = f"ERROR: {exc}"
                warnings.append(str(exc))

            tool_latency_ms = (time.perf_counter() - t_tool) * 1000
            logger.info(
                "Tool result: tool=%r  latency=%.0f ms  snippet=%s",
                tool_name,
                tool_latency_ms,
                result_text[:300],
            )

            tool_response_parts.append(
                genai_types.Part(
                    function_response=genai_types.FunctionResponse(
                        name=tool_name,
                        response={"result": result_text},
                    )
                )
            )

        # Append tool responses to conversation
        contents.append(
            genai_types.Content(role="user", parts=tool_response_parts)
        )

    else:
        # Loop cap reached
        cap_warning = (
            f"Agent loop capped at {MAX_HOPS} iterations. Review query carefully."
        )
        warnings.append(cap_warning)
        logger.warning(cap_warning)
        final_text = final_text or ""

    return _parse_agent_output(final_text or "", sources, warnings)


# ── Helpers ────────────────────────────────────────────────────────────────────


async def _generate_with_retry(
    client: genai.Client,
    model: str,
    contents: list,
    config: genai_types.GenerateContentConfig,
    hop: int,
) -> Any:
    """
    Call ``client.aio.models.generate_content`` with exponential backoff.

    Retries up to ``_MAX_RETRIES`` times on:
      • 429 RESOURCE_EXHAUSTED  (rate limit / quota — wait and retry)

    Raises ``RuntimeError`` immediately on any other error.
    """
    delay = _RETRY_BASE_DELAY
    for attempt in range(1, _MAX_RETRIES + 2):  # +2 so last attempt can raise
        try:
            return await client.aio.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        except Exception as exc:
            exc_str = str(exc)
            is_rate_limit = "429" in exc_str or "RESOURCE_EXHAUSTED" in exc_str

            if is_rate_limit and attempt <= _MAX_RETRIES:
                # Parse suggested retry delay from the error body if present
                suggested = _parse_retry_delay(exc_str)
                wait = max(delay, suggested)
                logger.warning(
                    "Gemini 429 on hop %d (attempt %d/%d) — waiting %.1f s before retry.",
                    hop,
                    attempt,
                    _MAX_RETRIES,
                    wait,
                )
                await asyncio.sleep(wait)
                delay *= 2  # exponential backoff
                continue

            # Non-retryable or retries exhausted
            logger.error(
                "Gemini API error on hop %d (attempt %d): %s",
                hop,
                attempt,
                exc,
                exc_info=True,
            )
            raise RuntimeError(f"Gemini API error: {exc}") from exc


def _parse_retry_delay(error_str: str) -> float:
    """
    Extract the ``retryDelay`` value (in seconds) from a Gemini 429 error string.
    Returns 0.0 if not found — the caller will fall back to the exponential delay.
    """
    import re as _re
    m = _re.search(r"retry(?:Delay|_delay)['\"]?\s*[:=]\s*['\"]?(\d+)", error_str, _re.IGNORECASE)
    if m:
        return float(m.group(1))
    return 0.0



def _flatten_mcp_content(content: Any) -> str:
    """Convert MCP content (list of TextContent / BlobContent) to a plain string."""
    if isinstance(content, list):
        parts = []
        for item in content:
            if hasattr(item, "text"):
                parts.append(item.text)
            else:
                parts.append(str(item))
        return "\n".join(parts)
    return str(content)



def _fix_json_string_newlines(text: str) -> str:
    """
    Scan the text character-by-character and replace unescaped literal
    newlines / carriage-returns / tabs that appear INSIDE a JSON string
    value with their proper JSON escape sequences.

    This handles the common case where an LLM outputs a JSON object
    with actual newline characters inside string values, making the
    JSON technically invalid and causing json.loads() to fail.
    """
    result: list[str] = []
    in_string = False
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == "\\" and in_string:
            # Escape sequence — pass through backslash AND the next char unchanged
            result.append(c)
            i += 1
            if i < n:
                result.append(text[i])
            i += 1
            continue
        if c == '"':
            in_string = not in_string
            result.append(c)
        elif in_string and c == "\n":
            result.append("\\n")
        elif in_string and c == "\r":
            result.append("\\r")
        elif in_string and c == "\t":
            result.append("\\t")
        else:
            result.append(c)
        i += 1
    return "".join(result)


def _parse_agent_output(
    raw: str, extra_sources: list[str], extra_warnings: list[str]
) -> dict[str, Any]:
    """
    Parse the agent's final text as JSON.

    Attempts three strategies in order:
      1. Direct json.loads() on the cleaned text.
      2. json.loads() after fixing unescaped literal newlines inside strings
         (the most common Gemini output defect).
      3. Fallback: treat entire text as raw SQL with a warning.
    """
    # Strip markdown fences if the model added them despite instructions
    clean = re.sub(r"^```(?:json)?\s*", "", raw.strip(), flags=re.MULTILINE)
    clean = re.sub(r"```\s*$", "", clean.strip(), flags=re.MULTILINE)
    clean = clean.strip()

    parsed: dict | None = None

    # Strategy 1 — direct parse
    try:
        parsed = json.loads(clean)
    except (json.JSONDecodeError, ValueError):
        pass

    # Strategy 2 — fix literal newlines inside string values, then retry
    if parsed is None:
        try:
            fixed = _fix_json_string_newlines(clean)
            parsed = json.loads(fixed)
            logger.debug("JSON parsed after newline fix.")
        except (json.JSONDecodeError, ValueError):
            pass

    if parsed is not None:
        sql = parsed.get("sql", "")
        sources = parsed.get("sources", []) + extra_sources
        warnings = parsed.get("warnings", []) + extra_warnings
    else:
        # Strategy 3 — fallback: treat entire output as SQL
        logger.warning(
            "Agent did not return valid JSON after all repair attempts — "
            "treating raw output as SQL. First 200 chars: %s",
            clean[:200],
        )
        sql = clean
        sources = extra_sources
        warnings = extra_warnings + [
            "Agent output was not in the expected JSON format. "
            "Extracted raw text as SQL — review carefully."
        ]

    # De-duplicate while preserving insertion order
    sources = list(dict.fromkeys(sources))
    warnings = list(dict.fromkeys(warnings))

    return {"sql": sql, "sources": sources, "warnings": warnings}
