"""
Streamlit frontend for the Context-Aware SQL Generator.

Run with:
    streamlit run frontend/app.py
"""

from __future__ import annotations

import httpx
import pandas as pd
import streamlit as st

# ── Page config ────────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Context-Aware SQL Generator",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Design system CSS ──────────────────────────────────────────────────────────
# Palette:
#   --bg-0   : #07090f   (deepest background — app canvas)
#   --bg-1   : #0d1117   (sidebar / secondary panels)
#   --bg-2   : #111827   (card / message background)
#   --bg-3   : #1a2235   (elevated card / hover)
#   --violet : #6366f1   (primary accent)
#   --violet-d: #4f46e5  (pressed / active violet)
#   --blue   : #3b82f6   (secondary accent)
#   --border : #1e2d45   (subtle border)
#   --border-a: rgba(99,102,241,0.25)  (accent border)
#   --text-hi: #f1f5f9   (high-emphasis text — headings)
#   --text-md: #cbd5e1   (medium — body)
#   --text-lo: #64748b   (low — captions, labels)
# ─────────────────────────────────────────────────────────────────────────────

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

/* ── Reset & base ──────────────────────────────────────────────────────── */
html, body, [class*="css"], .stApp {
    font-family: 'Inter', sans-serif !important;
}

/* App canvas */
.stApp {
    background-color: #07090f !important;
}

/* ── Sidebar ────────────────────────────────────────────────────────────── */
[data-testid="stSidebar"] {
    background-color: #0d1117 !important;
    border-right: 1px solid #1e2d45 !important;
}
[data-testid="stSidebar"] p,
[data-testid="stSidebar"] span,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] li,
[data-testid="stSidebar"] div {
    color: #cbd5e1 !important;
}
[data-testid="stSidebar"] h1,
[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3,
[data-testid="stSidebar"] strong {
    color: #f1f5f9 !important;
}
/* Sidebar buttons */
[data-testid="stSidebar"] .stButton > button {
    background-color: #111827 !important;
    color: #cbd5e1 !important;
    border: 1px solid #1e2d45 !important;
    border-radius: 5px !important;
    font-size: 0.8rem !important;
    font-weight: 400 !important;
    text-align: left !important;
    transition: background-color 0.15s ease, border-color 0.15s ease;
}
[data-testid="stSidebar"] .stButton > button:hover {
    background-color: #1a2235 !important;
    border-color: #6366f1 !important;
    color: #f1f5f9 !important;
}
/* Dividers in sidebar */
[data-testid="stSidebar"] hr {
    border-color: #1e2d45 !important;
}
[data-testid="stSidebar"] .stCaption,
[data-testid="stSidebar"] .stCaption * {
    color: #64748b !important;
}

/* ── Main text elements ─────────────────────────────────────────────────── */
p, li, span:not([data-testid]), div.stMarkdown p {
    color: #cbd5e1 !important;
}
h1, h2, h3, h4 {
    color: #f1f5f9 !important;
}
.stCaption, .stCaption * {
    color: #64748b !important;
}
label {
    color: #94a3b8 !important;
}

/* ── Page header card ───────────────────────────────────────────────────── */
.page-header {
    background: linear-gradient(135deg, #0f1729 0%, #111827 60%, #130d2b 100%);
    border: 1px solid rgba(99, 102, 241, 0.25);
    border-radius: 8px;
    padding: 1.5rem 2rem;
    margin-bottom: 1.5rem;
}
.page-header-title {
    font-size: 1.35rem;
    font-weight: 700;
    color: #f1f5f9;
    margin: 0 0 0.35rem 0;
    letter-spacing: -0.015em;
}
.page-header-sub {
    font-size: 0.85rem;
    color: #94a3b8;
    margin: 0;
    line-height: 1.6;
}

/* ── Chat messages ──────────────────────────────────────────────────────── */
[data-testid="stChatMessage"] {
    background-color: #111827 !important;
    border: 1px solid #1e2d45 !important;
    border-radius: 8px !important;
    margin-bottom: 0.75rem !important;
    padding: 0.25rem 0 !important;
}
/* Chat avatar icon area */
[data-testid="stChatMessage"] [data-testid="stChatMessageAvatarUser"],
[data-testid="stChatMessage"] [data-testid="stChatMessageAvatarAssistant"] {
    background-color: #1a2235 !important;
}

/* ── Section labels ─────────────────────────────────────────────────────── */
.section-label {
    font-size: 0.68rem;
    font-weight: 600;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: #6366f1;
    margin: 1.1rem 0 0.4rem 0;
}

/* ── Source, warning, error chips ──────────────────────────────────────── */
.chip {
    border-radius: 5px;
    padding: 0.45rem 0.85rem;
    margin: 0.25rem 0;
    font-size: 0.825rem;
    line-height: 1.5;
}
.chip-source {
    background-color: #0c1f12;
    border: 1px solid #166534;
    color: #4ade80;
}
.chip-warning {
    background-color: #1c1408;
    border: 1px solid #92400e;
    color: #fbbf24;
}
.chip-error {
    background-color: #1f0a0a;
    border: 1px solid #991b1b;
    color: #f87171;
}
.chip-success {
    background-color: #0c1f12;
    border: 1px solid #166534;
    color: #4ade80;
}

/* ── Result meta line ───────────────────────────────────────────────────── */
.result-meta {
    font-size: 0.78rem;
    color: #64748b;
    margin-bottom: 0.5rem;
    font-family: 'JetBrains Mono', monospace;
}

/* ── Status badges in sidebar ───────────────────────────────────────────── */
.status-row {
    font-size: 0.8rem;
    color: #94a3b8;
    margin: 0.2rem 0;
    display: flex;
    align-items: center;
    gap: 0.4rem;
}
.badge-up {
    background-color: #052e16;
    color: #4ade80;
    border: 1px solid #166534;
    padding: 0.1rem 0.45rem;
    border-radius: 3px;
    font-size: 0.7rem;
    font-weight: 600;
    letter-spacing: 0.05em;
    font-family: 'JetBrains Mono', monospace;
}
.badge-down {
    background-color: #1f0a0a;
    color: #f87171;
    border: 1px solid #991b1b;
    padding: 0.1rem 0.45rem;
    border-radius: 3px;
    font-size: 0.7rem;
    font-weight: 600;
    letter-spacing: 0.05em;
    font-family: 'JetBrains Mono', monospace;
}

/* ── Primary action button (non-sidebar) ────────────────────────────────── */
.stButton > button {
    background-color: #6366f1 !important;
    color: #ffffff !important;
    border: none !important;
    border-radius: 5px !important;
    font-weight: 500 !important;
    font-size: 0.85rem !important;
}
.stButton > button:hover {
    background-color: #4f46e5 !important;
}

/* ── Chat input ─────────────────────────────────────────────────────────── */
[data-testid="stChatInput"] {
    background-color: #111827 !important;
    border: 1px solid #1e2d45 !important;
    border-radius: 8px !important;
    color: #f1f5f9 !important;
}
[data-testid="stChatInput"]:focus-within {
    border-color: #6366f1 !important;
    box-shadow: 0 0 0 2px rgba(99, 102, 241, 0.15) !important;
}
[data-testid="stChatInput"] textarea {
    color: #f1f5f9 !important;
    background-color: transparent !important;
}
[data-testid="stChatInput"] textarea::placeholder {
    color: #475569 !important;
}

/* ── Code blocks ────────────────────────────────────────────────────────── */
.stCode, .stCode > div {
    background-color: #0d1117 !important;
    border: 1px solid #1e2d45 !important;
    border-radius: 6px !important;
}
.stCode pre, .stCode code {
    background-color: transparent !important;
    color: #e2e8f0 !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 0.82rem !important;
}

/* ── Dataframe ──────────────────────────────────────────────────────────── */
.stDataFrame {
    border: 1px solid #1e2d45 !important;
    border-radius: 6px !important;
    overflow: hidden !important;
}
.stDataFrame [data-testid="stDataFrameResizable"] {
    background-color: #0d1117 !important;
}

/* ── Spinner ────────────────────────────────────────────────────────────── */
.stSpinner > div {
    border-top-color: #6366f1 !important;
}
.stSpinner p, .stSpinner span {
    color: #94a3b8 !important;
}

/* ── Horizontal rule ────────────────────────────────────────────────────── */
hr {
    border-color: #1e2d45 !important;
}

/* ── Error / info / warning Streamlit components ────────────────────────── */
[data-testid="stAlert"] {
    border-radius: 6px !important;
}

/* ── Model selector ────────────────────────────────────────────────────── */
[data-testid="stSidebar"] .stSelectbox > div > div {
    background-color: #111827 !important;
    border: 1px solid #1e2d45 !important;
    border-radius: 5px !important;
    color: #f1f5f9 !important;
    font-size: 0.82rem !important;
    transition: border-color 0.15s ease;
}
[data-testid="stSidebar"] .stSelectbox > div > div:hover,
[data-testid="stSidebar"] .stSelectbox > div > div:focus-within {
    border-color: #6366f1 !important;
    box-shadow: 0 0 0 2px rgba(99, 102, 241, 0.12) !important;
}
[data-testid="stSidebar"] .stSelectbox label {
    color: #94a3b8 !important;
    font-size: 0.75rem !important;
    font-weight: 600 !important;
    letter-spacing: 0.04em !important;
    text-transform: uppercase !important;
}
/* Selectbox dropdown list */
[data-testid="stSidebar"] .stSelectbox [role="listbox"] {
    background-color: #111827 !important;
    border: 1px solid #1e2d45 !important;
}
[data-testid="stSidebar"] .stSelectbox [role="option"] {
    color: #cbd5e1 !important;
    background-color: #111827 !important;
}
[data-testid="stSidebar"] .stSelectbox [role="option"]:hover {
    background-color: #1a2235 !important;
    color: #f1f5f9 !important;
}
.model-tier {
    font-size: 0.68rem;
    font-weight: 600;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    padding: 0.08rem 0.4rem;
    border-radius: 3px;
    font-family: 'JetBrains Mono', monospace;
    display: inline-block;
    margin-left: 0.3rem;
}
.tier-fast {
    background-color: #052e16;
    color: #4ade80;
    border: 1px solid #166534;
}
.tier-balanced {
    background-color: #0c1a3d;
    color: #60a5fa;
    border: 1px solid #1e40af;
}
.tier-lite {
    background-color: #1c1408;
    color: #fbbf24;
    border: 1px solid #92400e;
}
.badge-paid {
    background-color: #2d1a0a;
    color: #fb923c;
    border: 1px solid #9a3412;
    font-size: 0.65rem;
    font-weight: 600;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    padding: 0.08rem 0.4rem;
    border-radius: 3px;
    font-family: 'JetBrains Mono', monospace;
    display: inline-block;
    margin-left: 0.25rem;
}
.badge-free {
    background-color: #052e16;
    color: #4ade80;
    border: 1px solid #166534;
    font-size: 0.65rem;
    font-weight: 600;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    padding: 0.08rem 0.4rem;
    border-radius: 3px;
    font-family: 'JetBrains Mono', monospace;
    display: inline-block;
    margin-left: 0.25rem;
}
.model-info-row {
    display: flex;
    align-items: center;
    gap: 0.35rem;
    margin-top: 0.3rem;
    margin-bottom: 0.1rem;
}
.paid-warning {
    background-color: #1f0f04;
    border: 1px solid #9a3412;
    border-radius: 5px;
    padding: 0.5rem 0.7rem;
    margin-top: 0.45rem;
    font-size: 0.75rem;
    color: #fb923c;
    line-height: 1.5;
}

/* ── Scrollbar ──────────────────────────────────────────────────────────── */
::-webkit-scrollbar { width: 5px; height: 5px; }
::-webkit-scrollbar-track { background: #07090f; }
::-webkit-scrollbar-thumb { background: #1e2d45; border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: #6366f1; }

/* ── Block container top padding ────────────────────────────────────────── */
.block-container { padding-top: 1.5rem !important; }

/* ── Remove Streamlit top decoration bar ───────────────────────────────── */
[data-testid="stDecoration"] { display: none; }

/* ── Floating copyright banner ─────────────────────────────────────────── */
.copyright-banner {
    position: fixed;
    bottom: 1rem;
    right: 1.2rem;
    z-index: 9999;
    display: flex;
    align-items: center;
    gap: 0.45rem;
    background: rgba(13, 17, 23, 0.75);
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    border: 1px solid rgba(99, 102, 241, 0.15);
    border-radius: 20px;
    padding: 0.35rem 0.9rem;
    opacity: 0.45;
    transition: opacity 0.35s ease, border-color 0.35s ease, box-shadow 0.35s ease;
    animation: copyrightFadeIn 1.2s ease-out;
    cursor: default;
    pointer-events: auto;
}
.copyright-banner:hover {
    opacity: 1;
    border-color: rgba(99, 102, 241, 0.5);
    box-shadow: 0 0 18px rgba(99, 102, 241, 0.12);
}
.copyright-banner .cr-icon {
    font-size: 0.7rem;
    color: #6366f1;
}
.copyright-banner .cr-text {
    font-size: 0.68rem;
    font-weight: 500;
    color: #94a3b8;
    letter-spacing: 0.02em;
    font-family: 'Inter', sans-serif;
    white-space: nowrap;
}
.copyright-banner .cr-name {
    color: #c7d2fe;
    font-weight: 600;
}
.copyright-banner:hover .cr-text {
    color: #cbd5e1;
}
.copyright-banner:hover .cr-name {
    color: #a5b4fc;
}
@keyframes copyrightFadeIn {
    0%   { opacity: 0; transform: translateY(8px); }
    100% { opacity: 0.45; transform: translateY(0); }
}
</style>
""", unsafe_allow_html=True)

# ── Constants ──────────────────────────────────────────────────────────────────

API_BASE_URL = "http://localhost:8000"
REQUEST_TIMEOUT = 180

# ── Session state ──────────────────────────────────────────────────────────────

if "messages" not in st.session_state:
    st.session_state.messages = []

if "backend_status" not in st.session_state:
    st.session_state.backend_status = None

if "available_models" not in st.session_state:
    st.session_state.available_models = None

if "selected_model" not in st.session_state:
    st.session_state.selected_model = None


# ── Helpers ────────────────────────────────────────────────────────────────────


def check_backend_health() -> dict | None:
    try:
        r = httpx.get(f"{API_BASE_URL}/health", timeout=5)
        r.raise_for_status()
        return r.json()
    except Exception:
        return None


def fetch_available_models() -> dict | None:
    """Fetch the list of available models from the backend."""
    try:
        r = httpx.get(f"{API_BASE_URL}/models", timeout=5)
        r.raise_for_status()
        return r.json()
    except Exception:
        return None


def call_generate_sql(prompt: str, model: str | None = None) -> dict:
    payload: dict = {"prompt": prompt}
    if model:
        payload["model"] = model
    with httpx.Client(timeout=REQUEST_TIMEOUT) as client:
        resp = client.post(
            f"{API_BASE_URL}/generate-sql",
            json=payload,
        )
        resp.raise_for_status()
        return resp.json()


def status_html(label: str, ok: bool) -> str:
    badge = f'<span class="badge-up">UP</span>' if ok else f'<span class="badge-down">DOWN</span>'
    return f'<div class="status-row">{label} {badge}</div>'


# ── Sidebar ────────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("### SQL Generator")
    st.caption("Context-Aware via MCP + Gemini")
    st.divider()

    # ── Model selector ─────────────────────────────────────────────────────
    # Fetch models from backend on first load
    if st.session_state.available_models is None:
        st.session_state.available_models = fetch_available_models()

    models_data = st.session_state.available_models
    if models_data and models_data.get("models"):
        model_list = models_data["models"]
        model_ids = [m["id"] for m in model_list]
        model_labels = [m["name"] for m in model_list]
        tier_map = {m["id"]: m.get("tier", "") for m in model_list}
        free_map = {m["id"]: m.get("free_tier", True) for m in model_list}

        # Determine current selection index
        default_model = models_data.get("default", model_ids[0])
        if st.session_state.selected_model and st.session_state.selected_model in model_ids:
            current_idx = model_ids.index(st.session_state.selected_model)
        elif default_model in model_ids:
            current_idx = model_ids.index(default_model)
        else:
            current_idx = 0

        selected_label = st.selectbox(
            "Model",
            options=model_labels,
            index=current_idx,
            key="model_selector",
        )
        selected_id = model_ids[model_labels.index(selected_label)]
        st.session_state.selected_model = selected_id

        # Show tier badge + free/paid badge
        tier = tier_map.get(selected_id, "")
        tier_class = f"tier-{tier}" if tier else ""
        is_free = free_map.get(selected_id, True)
        plan_badge = '<span class="badge-free">FREE</span>' if is_free else '<span class="badge-paid">PAID</span>'
        st.markdown(
            f'<div class="model-info-row">'
            f'<span class="model-tier {tier_class}">{tier}</span>'
            f'{plan_badge}'
            f'</div>',
            unsafe_allow_html=True,
        )

        # Warning for paid-only models
        if not is_free:
            st.markdown(
                '<div class="paid-warning">'
                '⚠ This model requires a <strong>paid API key</strong>. '
                'Free-tier keys have zero quota for this model and requests will fail with a 429 error.'
                '</div>',
                unsafe_allow_html=True,
            )
    else:
        st.caption("⚠ Models unavailable — backend offline?")

    st.divider()

    st.markdown("**Backend Status**")
    if st.button("Refresh Status", use_container_width=True):
        st.session_state.backend_status = check_backend_health()
        st.session_state.available_models = fetch_available_models()

    if st.session_state.backend_status is None:
        st.session_state.backend_status = check_backend_health()

    h = st.session_state.backend_status
    if h:
        st.markdown(status_html("API", True), unsafe_allow_html=True)
        st.markdown(status_html("MySQL MCP", h.get("mysql_mcp") == "up"), unsafe_allow_html=True)
        st.markdown(status_html("Confluence MCP", h.get("confluence_mcp") == "up"), unsafe_allow_html=True)
        st.caption(f"Tools: {h.get('tools_registered', '0')} registered")
    else:
        st.markdown(status_html("API", False), unsafe_allow_html=True)
        st.caption("Start the backend first:\nuvicorn backend.main:app --reload")

    st.divider()

    st.markdown("**How It Works**")
    st.markdown("""
1. Searches Confluence for business term definitions
2. Introspects MySQL schema live
3. Gemini generates context-aware SQL
4. SQL is executed and results returned
    """)

    st.divider()

    if st.button("Clear Chat", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    st.markdown("**Example Prompts**")
    examples = [
        "Show all enterprise customers with active subscriptions",
        "What is the total MRR from active subscriptions?",
        "List orders placed in the last 7 days",
        "Find all churned customers and their last plan",
        "Show dormant users with no login in 30 days",
    ]
    for ex in examples:
        label = ex if len(ex) <= 46 else ex[:46] + "..."
        if st.button(label, use_container_width=True, key=f"ex_{hash(ex)}"):
            st.session_state["prefill_prompt"] = ex
            st.rerun()


# ── Page header ────────────────────────────────────────────────────────────────

st.markdown("""
<div class="page-header">
    <div class="page-header-title">Context-Aware SQL Generator</div>
    <div class="page-header-sub">
        Describe what you need in plain English. The agent consults your Confluence
        documentation and live MySQL schema to generate a semantically correct query,
        then executes it and returns the results immediately.
    </div>
</div>
""", unsafe_allow_html=True)


# ── Response renderer ──────────────────────────────────────────────────────────


def _render_response(data: dict) -> None:
    """Render a complete generation + execution response."""
    sql: str = data.get("sql", "")
    sources: list[str] = data.get("sources", [])
    warnings: list[str] = data.get("warnings", [])
    result: dict | None = data.get("result")

    # Confluence sources
    if sources:
        st.markdown('<div class="section-label">Confluence Sources Referenced</div>', unsafe_allow_html=True)
        for src in sources:
            st.markdown(f'<div class="chip chip-source">{src}</div>', unsafe_allow_html=True)

    # Generated SQL
    st.markdown('<div class="section-label">Generated SQL</div>', unsafe_allow_html=True)
    st.code(sql, language="sql")

    # Execution results
    st.markdown('<div class="section-label">Query Results</div>', unsafe_allow_html=True)

    if result is None:
        st.markdown(
            '<div class="chip chip-warning">SQL was not executed — no result available.</div>',
            unsafe_allow_html=True,
        )
    elif result.get("execution_error"):
        st.markdown(
            f'<div class="chip chip-error">Execution error: {result["execution_error"]}</div>',
            unsafe_allow_html=True,
        )
    elif result.get("columns"):
        row_count = result.get("row_count", 0)
        st.markdown(
            f'<div class="result-meta">{row_count} row{"s" if row_count != 1 else ""} returned</div>',
            unsafe_allow_html=True,
        )
        df = pd.DataFrame(result["rows"], columns=result["columns"])
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        affected = result.get("row_count", 0)
        st.markdown(
            f'<div class="chip chip-success">Statement executed successfully — '
            f'{affected} row{"s" if affected != 1 else ""} affected.</div>',
            unsafe_allow_html=True,
        )

    # Warnings
    if warnings:
        st.markdown('<div class="section-label">Warnings</div>', unsafe_allow_html=True)
        for w in warnings:
            st.markdown(f'<div class="chip chip-warning">{w}</div>', unsafe_allow_html=True)


# ── Chat history ───────────────────────────────────────────────────────────────

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            st.markdown(msg["content"])
        else:
            if "data" in msg:
                _render_response(msg["data"])
            else:
                st.markdown(msg["content"])


# ── Chat input ─────────────────────────────────────────────────────────────────

prefill = st.session_state.pop("prefill_prompt", None)
user_prompt = st.chat_input("Describe the data you need in plain English...")
if prefill and not user_prompt:
    user_prompt = prefill

if user_prompt:
    st.session_state.messages.append({"role": "user", "content": user_prompt})
    with st.chat_message("user"):
        st.markdown(user_prompt)

    with st.chat_message("assistant"):
        with st.spinner("Consulting Confluence and MySQL schema, generating and executing SQL..."):
            try:
                data = call_generate_sql(user_prompt, model=st.session_state.selected_model)
                _render_response(data)
                st.session_state.messages.append({"role": "assistant", "data": data})

            except httpx.HTTPStatusError as exc:
                err = exc.response.text
                st.error(f"Backend error ({exc.response.status_code}): {err}")
                st.session_state.messages.append(
                    {"role": "assistant", "content": f"Error {exc.response.status_code}: {err}"}
                )

            except httpx.ConnectError:
                st.error(
                    "Cannot connect to the backend. "
                    "Run: uvicorn backend.main:app --reload --port 8000"
                )

            except Exception as exc:
                st.error(f"Unexpected error: {exc}")

# ── Floating copyright banner ───────────────────────────────────────────────────

st.markdown("""
<div class="copyright-banner">
    <span class="cr-icon">©</span>
    <span class="cr-text">2026 <span class="cr-name">Saptarshi Mandal</span></span>
</div>
""", unsafe_allow_html=True)
