# 01 — Overview

## Problem Statement

Writing SQL queries in a business context is harder than it looks. The reason is not SQL syntax — it is **ambiguity in business language**.

When a business analyst asks "show me all enterprise customers with active subscriptions", there are at least five non-obvious decisions that must be made correctly:

1. What defines an "enterprise" customer? (a plan tier? a contract value? a flag in the database?)
2. What makes a subscription "active"? (just the status column? or also the end date? what about trial accounts?)
3. Which tables need to be joined? (customers → subscriptions → plans)
4. Which columns hold the relevant values? (status, end_date, trial_end, tier)
5. What conditions should be excluded? (cancelled accounts, expired billing periods, trial-only subscriptions)

A developer new to the codebase must read internal documentation, talk to subject-matter experts, and cross-reference the database schema to get all five right. Even experienced developers routinely write queries that are syntactically valid but semantically wrong — for example, counting trial accounts as active revenue.

## What Was Built

A **Context-Aware SQL Generator** — a tool that resolves this ambiguity automatically.

The system accepts a plain-English description of what data you want, and returns:
1. A **semantically correct MySQL query** with inline explanatory comments
2. The **actual query results** — rows and columns — from executing that query
3. **Sources** — which Confluence pages informed the business logic
4. **Warnings** — any assumption or gap that the user should review

## How Context-Awareness Works

The system is "context-aware" in two specific senses:

### Business Context (Confluence)
Before writing any SQL, the AI agent searches the team's Confluence space for relevant documentation. It reads pages like "SaaS Platform — Data & Business Definitions" to find exact definitions: what "enterprise customer" means in terms of database columns, what conditions must be true for a subscription to count as "active", how revenue should be calculated. It uses these definitions to shape the query's WHERE clauses, JOINs, and exclusions.

### Structural Context (MySQL Schema)
The agent also introspects the live database schema — listing tables, describing columns, understanding data types and foreign key relationships. This ensures the generated SQL references real table and column names, uses correct JOIN conditions, and avoids type mismatches.

## Core Value Proposition

| Without this tool | With this tool |
|---|---|
| Developer must read Confluence manually | Agent reads Confluence automatically |
| Developer must run DESCRIBE TABLE manually | Agent introspects schema automatically |
| Query may encode wrong business assumptions | Query encodes documented business rules |
| Results require separate SQL client | Results returned directly in the UI |
| Knowledge is in people's heads | Knowledge is codified and reproducible |

## Scope and Boundaries

**In scope:**
- Natural-language to SQL translation for the configured MySQL database
- Automatic business-term resolution via Confluence
- Immediate query execution and tabular result display
- Multi-turn AI reasoning (up to 10 hops) before producing SQL

**Out of scope:**
- Multiple database support (only MySQL)
- Query history or saved queries
- Write operations (INSERT, UPDATE, DELETE) initiated by the user — generated DML is executed but the system is not designed for write workflows
- Multi-tenant or multi-database routing
