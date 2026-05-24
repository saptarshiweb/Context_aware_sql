# SaaS Platform — Data & Business Definitions

> **Space:** Engineering Wiki
> **Page title to use when creating in Confluence:** `SaaS Platform — Data & Business Definitions`
> **Purpose:** This page is the single source of truth for how business terms map to database fields in `saas_db`. Engineers must consult this page before writing any SQL that touches revenue, subscription, or customer data.

---

## 1. Customer Definitions

### 1.1 Enterprise Customer
An **Enterprise Customer** is any account whose *current active subscription* is on a plan with `tier = 'enterprise'`.

- Table: `customers` joined with `subscriptions` joined with `plans`
- Filter condition: `plans.tier = 'enterprise'`
- **Do NOT** include customers whose enterprise subscription has been cancelled or has an `end_date` in the past.

**Example query intent:** "Show me all enterprise customers" → join `customers → subscriptions → plans` where `plans.tier = 'enterprise'` AND the subscription is active.

### 1.2 Active Customer
An **Active Customer** is a customer where `customers.account_status = 'active'`.

Note: A customer can be `account_status = 'active'` but have no active subscription (e.g. their subscription expired). These are considered **Lapsed Customers** — not churned, not active subscribers.

### 1.3 Churned Customer
A **Churned Customer** is a customer where `customers.account_status = 'cancelled'`.

These customers have formally cancelled. Their historical subscription and order records are retained for analytics but they should be excluded from all operational reports by default.

### 1.4 Suspended Customer
A **Suspended Customer** has `customers.account_status = 'suspended'`. This is a temporary state (e.g. failed payment, fraud review). They are not counted as churned and may reactivate.

---

## 2. Subscription Definitions

### 2.1 Active Subscription
An **Active Subscription** must satisfy ALL of the following conditions:

1. `subscriptions.status = 'active'`
2. `subscriptions.end_date >= CURDATE()` — the billing period has not expired
3. `subscriptions.trial_end IS NULL OR subscriptions.trial_end < CURDATE()` — the account is past its free trial (trial-period accounts are **not** counted as active paying subscribers)

**Critical rule:** A subscription with `status = 'trialing'` is NEVER an Active Subscription for revenue purposes, even if `end_date` is in the future.

### 2.2 Trial Subscription
A **Trial Subscription** has `subscriptions.status = 'trialing'` and `subscriptions.trial_end >= CURDATE()`. These accounts have access but generate $0 recognised revenue.

### 2.3 Past-Due Subscription
A **Past-Due Subscription** has `subscriptions.status = 'past_due'`. The customer's payment failed but access has not yet been revoked. They are in a grace period (typically 14 days). Do not count past-due MRR as confirmed revenue.

### 2.4 Monthly Recurring Revenue (MRR)
**MRR** is stored directly in `subscriptions.mrr`. Only sum MRR from Active Subscriptions (see §2.1). Never include `trialing`, `past_due`, `cancelled`, or `paused` subscriptions in MRR totals.

### 2.5 Renewal
A subscription is considered **recently renewed** when `subscriptions.renewed_at` is not NULL and falls within the desired lookback window (e.g. last 30 days).

---

## 3. Plan / Tier Definitions

| Tier | `plans.tier` value | Price Range | Target Segment |
|---|---|---|---|
| Starter | `'starter'` | < $99/mo | Solo founders, small teams |
| Pro | `'pro'` | $99–$499/mo | Growing teams |
| Enterprise | `'enterprise'` | ≥ $500/mo | Large organisations, custom contracts |

### 3.1 Seat Limits
Each plan has a `plans.max_seats` limit. The actual seats in use are tracked in `subscriptions.seats_used`. A subscription is **over-seat** when `subscriptions.seats_used > plans.max_seats`.

---

## 4. Order / Revenue Definitions

### 4.1 Recognised Revenue
Only orders with `orders.status = 'paid'` are counted as recognised revenue.

- `'pending'` → awaiting payment, not recognised
- `'failed'` → payment failed, not recognised
- `'refunded'` → must be **subtracted** from revenue, not simply excluded

### 4.2 Net Revenue from Orders
`Net Order Revenue = SUM(amount) WHERE status = 'paid'`
`Gross Revenue = SUM(amount) WHERE status IN ('paid', 'refunded')`
`Refunded Amount = SUM(amount) WHERE status = 'refunded'`

---

## 5. User Definitions

### 5.1 Active User
An **Active User** is a `users` row where `users.is_active = 1`. Deactivated users (`is_active = 0`) retain their record for audit purposes but cannot log in.

### 5.2 Dormant User
A **Dormant User** is an active user (`is_active = 1`) who has not logged in for more than 30 days, i.e. `users.last_login_at < DATE_SUB(NOW(), INTERVAL 30 DAY)` OR `users.last_login_at IS NULL`.

---

## 6. Key Table Relationships

```
plans (id)
  └── subscriptions (plan_id → plans.id)
        └── customers (id)
              ├── subscriptions (customer_id → customers.id)
              ├── users         (customer_id → customers.id)
              ├── orders        (customer_id → customers.id)
              └── events        (customer_id → customers.id)
                    └── users   (user_id → users.id)
```

### Join cheat sheet for common reports

| Report | Tables to join |
|---|---|
| Enterprise customers with active subscriptions | `customers → subscriptions → plans` |
| Revenue by tier | `subscriptions → plans → orders` |
| Seat utilisation | `subscriptions → plans` |
| User activity per customer | `customers → users` |
| Events by subscription tier | `events → customers → subscriptions → plans` |

---

## 7. Common Pitfalls

- **Do not** use `subscriptions.status = 'active'` alone to find paying customers — always also check `end_date >= CURDATE()` and exclude trial accounts.
- **Do not** include `account_status = 'cancelled'` customers in any operational metric.
- **Do not** count `orders.status = 'refunded'` as positive revenue — subtract it.
- When joining `events` to `users`, note that `events.user_id` can be NULL (system-generated events have no user).
