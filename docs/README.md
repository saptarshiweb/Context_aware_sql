# Documentation Index

This folder contains the complete technical documentation for the **Context-Aware SQL Generator**.

## Documents

| File | Contents |
|---|---|
| [01_overview.md](./01_overview.md) | Problem statement, what was built, and the core value proposition |
| [02_architecture.md](./02_architecture.md) | Full system architecture, component diagram, and data flow |
| [03_technology_decisions.md](./03_technology_decisions.md) | Every technology, library, and design decision with rationale |
| [04_module_reference.md](./04_module_reference.md) | Detailed per-file/module reference for the entire codebase |
| [05_api_reference.md](./05_api_reference.md) | FastAPI endpoint specifications, request/response schemas |
| [06_data_model.md](./06_data_model.md) | Sample database schema — all 6 tables, relationships, and business rules |
| [07_agent_loop.md](./07_agent_loop.md) | The Gemini multi-turn agent loop in complete technical detail |

## Quick Links

- **Run the backend:** `uvicorn backend.main:app --reload --port 8000`
- **Run the frontend:** `streamlit run frontend/app.py`
- **Sample database:** `mysql -u root -p < sample_db.sql`
- **Confluence page content:** `confluence_page_content.md`
- **Setup instructions:** `INSTRUCTIONS.md`
