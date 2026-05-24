# 06 — Data Model

The sample database `saas_db` represents a **SaaS subscription platform**. It was designed specifically to have enough business-rule ambiguity that the AI agent meaningfully benefits from consulting Confluence before writing SQL.

---

## Entity Relationship Diagram

```
┌──────────┐         ┌──────────────┐         ┌────────────┐
│  plans   │◄────────│ subscriptions│────────►│  customers │
│          │  plan_id│              │customer_id│            │
│ id (PK)  │         │ id (PK)      │         │ id (PK)    │
│ name     │         │ customer_id  │         │ company_name│
│ tier     │         │ plan_id      │         │ email      │
│ price_mo │         │ status       │         │ country    │
│ max_seats│         │ start_date   │         │ account_st │
└──────────┘         │ end_date     │         │ created_at │
                     │ trial_end    │         └─────┬──────┘
                     │ seats_used   │               │
                     │ mrr          │               │ customer_id
                     │ renewed_at   │         ┌─────▼──────┐
                     └──────────────┘         │   users    │
                                              │            │
                     ┌──────────────┐         │ id (PK)    │
                     │   orders     │         │ customer_id│
                     │              │◄────────│ full_name  │
                     │ id (PK)      │customer_id│ email     │
                     │ customer_id  │         │ role       │
                     │ description  │         │ is_active  │
                     │ amount       │         │ last_login │
                     │ status       │         │ created_at │
                     │ ordered_at   │         └────────────┘
                     │ paid_at      │
                     └──────────────┘
                                              ┌────────────┐
                                              │   events   │
                                              │            │
                                              │ id (PK)    │
                                              │ customer_id│
                                              │ user_id    │
                                              │ event_type │
                                              │ properties │
                                              │ occurred_at│
                                              └────────────┘
```

---

## Table Definitions

### `plans`

Defines the subscription tiers available to customers.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | INT | PK, AUTO_INCREMENT | |
| `name` | VARCHAR(100) | NOT NULL | Display name (e.g. "Enterprise+") |
| `tier` | ENUM | NOT NULL | `'starter'`, `'pro'`, or `'enterprise'` |
| `price_monthly` | DECIMAL(10,2) | NOT NULL | Monthly list price |
| `max_seats` | INT | NOT NULL | Maximum user seats per subscription |

**Business rule (Confluence):**
- `tier = 'enterprise'` → Enterprise Plan (≥ $500/mo)
- `tier = 'pro'` → Pro Plan ($99–$499/mo)
- `tier = 'starter'` → Starter Plan (< $99/mo)

**Seed data (5 rows):**

| id | name | tier | price_monthly | max_seats |
|---|---|---|---|---|
| 1 | Starter | starter | 29.00 | 5 |
| 2 | Pro | pro | 149.00 | 25 |
| 3 | Business | pro | 399.00 | 100 |
| 4 | Enterprise | enterprise | 999.00 | 999 |
| 5 | Enterprise+ | enterprise | 2499.00 | 999 |

---

### `customers`

One row per paying account (company or individual).

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | INT | PK, AUTO_INCREMENT | |
| `company_name` | VARCHAR(255) | NOT NULL | |
| `email` | VARCHAR(255) | NOT NULL, UNIQUE | Billing email |
| `country` | VARCHAR(100) | NOT NULL, DEFAULT 'US' | |
| `account_status` | ENUM | NOT NULL | `'active'`, `'suspended'`, or `'cancelled'` |
| `created_at` | DATETIME | NOT NULL | Account creation timestamp |

**Business rules (Confluence):**
- **Enterprise Customer:** account on a plan with `tier = 'enterprise'`
- **Active Customer:** `account_status = 'active'`
- **Churned Customer:** `account_status = 'cancelled'`
- **Suspended Customer:** `account_status = 'suspended'` (temporary, not churned)

**Seed data (10 rows):** Acme Corp, Globex Solutions, Initech Ltd (cancelled), Umbrella Inc, Stark Industries, Wayne Enterprises, Pied Piper (suspended), Dunder Mifflin, Vandelay Industries, Bluth Company (cancelled)

---

### `subscriptions`

Tracks each billing period for a customer. A customer may have at most one current active subscription.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | INT | PK, AUTO_INCREMENT | |
| `customer_id` | INT | NOT NULL, FK → customers | |
| `plan_id` | INT | NOT NULL, FK → plans | |
| `status` | ENUM | NOT NULL | `'trialing'`, `'active'`, `'past_due'`, `'cancelled'`, `'paused'` |
| `start_date` | DATE | NOT NULL | Billing period start |
| `end_date` | DATE | NOT NULL | Billing period end |
| `trial_end` | DATE | NULL | NULL if no trial. Set during trial period |
| `seats_used` | INT | NOT NULL | Current seats in use |
| `mrr` | DECIMAL(10,2) | NOT NULL | Monthly Recurring Revenue for this subscription |
| `renewed_at` | DATETIME | NULL | Last successful renewal timestamp |

**Business rules (Confluence) — the most important table:**

**Active Subscription** (all three conditions must be true):
```sql
status = 'active'
AND end_date >= CURDATE()
AND (trial_end IS NULL OR trial_end < CURDATE())
```

**Trialing:** `status = 'trialing'` — NOT counted as active or revenue

**Past-Due:** `status = 'past_due'` — payment failed, in grace period, NOT confirmed revenue

**MRR:** Sum `mrr` only from Active Subscriptions (above definition)

**Seat overage:** `seats_used > plans.max_seats` (join required)

---

### `users`

Individual seat holders within a customer account.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | INT | PK, AUTO_INCREMENT | |
| `customer_id` | INT | NOT NULL, FK → customers | |
| `full_name` | VARCHAR(255) | NOT NULL | |
| `email` | VARCHAR(255) | NOT NULL, UNIQUE | Login email |
| `role` | ENUM | NOT NULL | `'owner'`, `'admin'`, `'member'`, `'viewer'` |
| `is_active` | TINYINT(1) | NOT NULL, DEFAULT 1 | 0 = deactivated (record retained) |
| `last_login_at` | DATETIME | NULL | NULL if never logged in |
| `created_at` | DATETIME | NOT NULL | |

**Business rules (Confluence):**
- **Active User:** `is_active = 1`
- **Dormant User:** `is_active = 1` AND `(last_login_at < DATE_SUB(NOW(), INTERVAL 30 DAY) OR last_login_at IS NULL)`

---

### `orders`

One-time purchases and add-ons (not recurring subscriptions).

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | INT | PK, AUTO_INCREMENT | |
| `customer_id` | INT | NOT NULL, FK → customers | |
| `description` | VARCHAR(255) | NOT NULL | |
| `amount` | DECIMAL(10,2) | NOT NULL | |
| `status` | ENUM | NOT NULL | `'pending'`, `'paid'`, `'refunded'`, `'failed'` |
| `ordered_at` | DATETIME | NOT NULL | |
| `paid_at` | DATETIME | NULL | NULL if not paid |

**Business rules (Confluence):**
- **Recognised Revenue:** `status = 'paid'` only
- **Refunded orders:** Must be **subtracted** from revenue totals, not just excluded

Revenue formulae:
```sql
-- Net recognised revenue
SUM(amount) WHERE status = 'paid'

-- Gross revenue (before refunds)
SUM(amount) WHERE status IN ('paid', 'refunded')

-- Total refunded
SUM(amount) WHERE status = 'refunded'
```

---

### `events`

Product usage events for analytics and engagement tracking.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | BIGINT | PK, AUTO_INCREMENT | |
| `customer_id` | INT | NOT NULL, FK → customers, INDEX | |
| `user_id` | INT | NULL, FK → users | NULL for system-generated events |
| `event_type` | VARCHAR(100) | NOT NULL | e.g. `'login'`, `'api_call'`, `'report_exported'` |
| `properties` | JSON | NULL | Event-specific metadata |
| `occurred_at` | DATETIME | NOT NULL, INDEX | |

**Note:** `user_id` can be NULL. When joining `events → users`, always use LEFT JOIN.

---

## Common Join Patterns

### Enterprise customers with active subscriptions
```sql
customers c
  JOIN subscriptions s ON s.customer_id = c.id
  JOIN plans p ON p.id = s.plan_id
WHERE
  p.tier = 'enterprise'
  AND s.status = 'active'
  AND s.end_date >= CURDATE()
  AND (s.trial_end IS NULL OR s.trial_end < CURDATE())
```

### Total MRR
```sql
SELECT SUM(s.mrr) AS total_mrr
FROM subscriptions s
WHERE
  s.status = 'active'
  AND s.end_date >= CURDATE()
  AND (s.trial_end IS NULL OR s.trial_end < CURDATE())
```

### Net order revenue
```sql
SELECT SUM(amount) AS net_revenue
FROM orders
WHERE status = 'paid'
```

### Dormant users
```sql
SELECT u.full_name, u.email, u.last_login_at, c.company_name
FROM users u
JOIN customers c ON c.id = u.customer_id
WHERE
  u.is_active = 1
  AND (
    u.last_login_at < DATE_SUB(NOW(), INTERVAL 30 DAY)
    OR u.last_login_at IS NULL
  )
```

### Subscriptions at risk (past-due)
```sql
SELECT c.company_name, s.mrr, s.status, s.end_date
FROM subscriptions s
JOIN customers c ON c.id = s.customer_id
WHERE s.status = 'past_due'
ORDER BY s.mrr DESC
```

---

## Why This Schema Was Designed This Way

The `saas_db` schema was purpose-built to demonstrate the value of context-aware SQL generation. Specifically:

1. **Multiple ambiguous business terms** — "enterprise", "active", "churned", "dormant" all have non-obvious SQL translations that require Confluence
2. **Multi-table joins required** — "enterprise customers" requires joining three tables (customers → subscriptions → plans)
3. **Multi-condition filters** — "active subscription" requires three simultaneous conditions, not just `status = 'active'`
4. **Revenue edge cases** — refunded orders must be handled differently from paid orders
5. **Nullable columns** — `trial_end`, `renewed_at`, `last_login_at`, `user_id` are all nullable and must be handled with IS NULL / IS NOT NULL correctly
6. **Type variety** — `DECIMAL`, `DATETIME`, `DATE`, `ENUM`, `JSON`, `TINYINT(1)`, `BIGINT` — all serialised correctly by `db.py`
