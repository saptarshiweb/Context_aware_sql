# FinCore Platform — Data & Business Definitions (v2)

> **Space:** Engineering Wiki  
> **Page title to use when creating in Confluence:** `FinCore Platform — Data & Business Definitions`  
> **Purpose:** This page is the single source of truth for how business terms map to database fields in `fincore_db`. Engineers and analysts **must** consult this page before writing any SQL that touches revenue, product usage, payment behaviour, or customer lifecycle data.  
> **Owner:** Revenue & Data Platform Team  
> **Last Reviewed:** 2026-05-24  

---

## 1. Customer Definitions

### 1.1 What Is a Customer?

A **Customer** is an organisation (B2B) or individual (B2C) with a registered account in the `customers` table. Each customer has exactly one row. Customers can subscribe to one or more **Products** independently — a customer may use the Analytics product on an Enterprise plan while using the Payments product on a Starter plan.

> **Critical distinction:** Customer-level `account_status` and product-level `customer_product_subscriptions.status` are independent fields. A customer can be globally `active` but have an individual product subscription `cancelled`. Always scope queries to the right level.

---

### 1.2 Customer Segments

| Segment | Business Definition | How to Identify |
|---|---|---|
| **High-Value Customer** | A customer whose total confirmed payments in the last 12 months exceed $50,000 | `SUM(payments.amount) WHERE payment_status = 'settled' AND paid_at >= DATE_SUB(NOW(), INTERVAL 12 MONTH) > 50000` |
| **Multi-Product Customer** | A customer actively using 2 or more distinct products | `COUNT(DISTINCT product_id) WHERE customer_product_subscriptions.status = 'active' >= 2` |
| **Single-Product Customer** | A customer with only one active product subscription | `COUNT(DISTINCT product_id) WHERE status = 'active' = 1` |
| **At-Risk Customer** | A customer with ≥ 1 failed payment in the last 30 days AND no successful payment in the same window | See §5.5 |
| **Champion Customer** | A High-Value Customer who is also Multi-Product | Intersection of both groups above |

---

### 1.3 Customer Lifecycle States

`customers.account_status` reflects the **global** lifecycle state of the account:

| Value | Meaning | Revenue Impact |
|---|---|---|
| `'active'` | Account in good standing | Include in all operational reports |
| `'suspended'` | Temporarily locked (payment dispute, fraud hold, compliance review) | Exclude from revenue reports; retain for churn-risk reports |
| `'churned'` | Customer formally offboarded; all product subscriptions cancelled | Exclude from operational reports; include in historical/cohort analytics |
| `'pending_kyc'` | Onboarding incomplete — KYC/KYB verification pending | Exclude from all revenue reports; include in onboarding funnel reports |

> **Rule:** A customer in `pending_kyc` state cannot be billed. Do not include them in any MRR or payment calculations.

---

### 1.4 Customer Acquisition Channel

`customers.acquisition_channel` records how the customer was acquired:

- `'organic'` — Self-serve signup through marketing site
- `'sales_led'` — Closed by an Account Executive
- `'partner_referral'` — Referred by a channel partner
- `'migration'` — Migrated from a legacy system

This field is used in cohort analysis and CAC (Customer Acquisition Cost) reporting. Never conflate `'migration'` customers with organic or sales-led for conversion rate analysis.

---

## 2. Product Definitions

### 2.1 The Product Catalogue

FinCore Platform offers four standalone products. Each product has its own plans and pricing. Customers subscribe to individual products, not the "platform" as a whole.

| Product Code | Product Name | Description |
|---|---|---|
| `ANALYTICS` | FinCore Analytics | Business intelligence dashboards, custom reports, and data exports |
| `PAYMENTS` | FinCore Payments | Payment gateway, reconciliation, and settlement engine |
| `RISK` | FinCore Risk | Real-time fraud scoring, compliance screening, and alert management |
| `LENDING` | FinCore Lending | Loan origination, disbursement tracking, and repayment scheduling |

> **Rule:** When a query asks about "what products a customer uses", join `customers → customer_product_subscriptions → products`. Do NOT assume that all customers use all products.

---

### 2.2 Product Plan Tiers

Each product has its own independent plan tiers. The tier names are shared across products for consistency, but plans are product-scoped (each row in `plans` belongs to exactly one `product_id`).

| Tier | Value | Typical Price Range | Target Segment |
|---|---|---|---|
| Starter | `'starter'` | < $200/mo | Small businesses, early-stage fintechs |
| Growth | `'growth'` | $200 – $999/mo | Mid-market, scaling companies |
| Enterprise | `'enterprise'` | ≥ $1,000/mo | Large institutions, banks, enterprise fintech |
| Custom | `'custom'` | Negotiated | Strategic accounts with bespoke SLAs |

> **Critical rule:** The `'custom'` tier is always enterprise-grade and must be included whenever a query asks for "enterprise customers." In SQL: `plans.tier IN ('enterprise', 'custom')`.

---

### 2.3 Product Feature Entitlements

Features that a customer can access are gated by their plan tier. These are tracked in `product_feature_usage`, not in the plans table itself. Key entitlements:

- **API Rate Limit:** Enforced per subscription. `customer_product_subscriptions.api_calls_limit` is the monthly cap. `customer_product_subscriptions.api_calls_used` is the current usage.
- **Over-Limit State:** A subscription is **over-limit** when `api_calls_used > api_calls_limit`. These customers must be flagged for plan upgrade outreach.
- **Data Retention Window:** Defined in `plans.data_retention_days`. Enterprise plans retain data for 365+ days. Starter plans retain for 90 days.

---

## 3. Product Subscription Definitions

### 3.1 Active Product Subscription

An **Active Product Subscription** must satisfy ALL of the following:

1. `customer_product_subscriptions.status = 'active'`
2. `customer_product_subscriptions.end_date >= CURDATE()` — billing period not expired
3. `customer_product_subscriptions.trial_end IS NULL OR customer_product_subscriptions.trial_end < CURDATE()` — customer is past the free trial window
4. `customers.account_status NOT IN ('churned', 'pending_kyc')` — the parent account must be in good standing

> **Warning:** Checking only `customer_product_subscriptions.status = 'active'` is not sufficient. A subscription row may have `status = 'active'` even when the parent customer account is `churned` (during the grace period before the batch job cleans it up). Always join back to `customers` and filter on `account_status`.

---

### 3.2 Subscription Status Values

| Status | Meaning | Include in MRR? | Include in Active Count? |
|---|---|---|---|
| `'trialing'` | Free trial, no payment taken | ❌ No | ❌ No |
| `'active'` | Paid and current | ✅ Yes | ✅ Yes |
| `'past_due'` | Payment failed; in grace period (14 days) | ❌ No | ✅ Yes (with flag) |
| `'paused'` | Deliberately paused by customer or CS | ❌ No | ❌ No |
| `'cancelled'` | Subscription terminated | ❌ No | ❌ No |

> **Rule:** `past_due` subscriptions are included in active seat counts (the customer still has access) but must NEVER be included in MRR totals. They must be reported separately as **At-Risk MRR**.

---

### 3.3 Monthly Recurring Revenue (MRR) per Product

`customer_product_subscriptions.mrr` stores the MRR value for each active product subscription. To calculate **Platform MRR**, sum MRR across all active product subscriptions:

```sql
-- Platform MRR (correct)
SELECT SUM(cps.mrr) AS platform_mrr
FROM customer_product_subscriptions cps
JOIN customers c ON c.id = cps.customer_id
WHERE cps.status = 'active'
  AND cps.end_date >= CURDATE()
  AND (cps.trial_end IS NULL OR cps.trial_end < CURDATE())
  AND c.account_status NOT IN ('churned', 'pending_kyc');
```

> **Do NOT** sum MRR from `past_due`, `trialing`, or `paused` subscriptions in any MRR figure presented to Finance or leadership.

---

### 3.4 Cross-Product MRR Attribution

When a customer subscribes to multiple products, each subscription's MRR is counted independently. There is no deduplication. A customer paying $999/mo for ANALYTICS and $1,500/mo for PAYMENTS contributes $2,499 to Platform MRR.

For product-level MRR breakdowns, always group by `products.code` or `products.name`.

---

## 4. User & Seat Definitions

### 4.1 Active User

A **User** in `users` represents an individual seat holder within a customer account. A user can be assigned to one or more product subscriptions via `user_product_access`.

An **Active User** satisfies:
- `users.is_active = 1`
- `user_product_access.access_status = 'granted'`
- The linked `customer_product_subscriptions.status = 'active'`

### 4.2 Dormant User

A **Dormant User** is an active user who has not performed any tracked event in the last 60 days:
- `users.last_activity_at < DATE_SUB(NOW(), INTERVAL 60 DAY)` OR `users.last_activity_at IS NULL`

Dormant users still occupy a seat and count toward `seats_used`. This is a billing concern — customers are paying for unused seats.

### 4.3 Seat Overage

A subscription is in **Seat Overage** when `customer_product_subscriptions.seats_used > plans.max_seats`. This triggers:
1. An automated overage invoice (tracked in `invoices` with `invoice_type = 'seat_overage'`)
2. A Customer Success alert

> **Rule:** When reporting seat utilisation, always compare `customer_product_subscriptions.seats_used` against `plans.max_seats`, NOT against a hardcoded number.

---

## 5. Payment Definitions

### 5.1 Payment vs. Invoice vs. Order

These are three distinct concepts:

| Entity | Table | Purpose |
|---|---|---|
| **Invoice** | `invoices` | A bill issued to the customer. Can be for recurring subscription, seat overage, or professional services. |
| **Payment** | `payments` | An actual financial transaction attempting to settle an invoice. One invoice can have multiple payment attempts. |
| **Order** | `orders` | A one-time, non-recurring purchase (e.g., implementation service, data migration, add-on module). |

> **Critical rule:** Do NOT conflate payments and orders when calculating revenue. Revenue recognition logic differs:  
> - Subscription revenue is recognised from `payments` linked to `invoices` of `invoice_type = 'subscription'`.  
> - One-time revenue is recognised from `orders` with `status = 'completed'`.

---

### 5.2 Payment Status Lifecycle

```
[initiated] → [processing] → [settled]
                           → [failed]
                           → [disputed]
[settled] → [refunded]
[failed]  → [retried] → (back to processing)
```

| Status | Meaning | Count as Revenue? |
|---|---|---|
| `'initiated'` | Payment request sent to processor | ❌ No |
| `'processing'` | Awaiting processor confirmation | ❌ No |
| `'settled'` | Payment successfully collected | ✅ Yes |
| `'failed'` | Payment declined or timed out | ❌ No |
| `'disputed'` | Customer filed a chargeback | ❌ No (hold until resolved) |
| `'refunded'` | Payment reversed after settlement | ❌ Subtract from revenue |
| `'retried'` | Failed payment queued for retry | ❌ No |

### 5.3 Recognised Payment Revenue

Only payments with `payments.payment_status = 'settled'` are recognised revenue.

```sql
-- Recognised payment revenue for a given customer
SELECT c.company_name, SUM(p.amount) AS total_settled
FROM payments p
JOIN invoices i ON i.id = p.invoice_id
JOIN customers c ON c.id = i.customer_id
WHERE p.payment_status = 'settled'
  AND c.id = :customer_id
GROUP BY c.company_name;
```

### 5.4 Total Amount a Customer Has Paid

When the business asks **"how much has customer X paid?"**, the correct answer is:

```sql
SELECT
    c.id                    AS customer_id,
    c.company_name,
    SUM(p.amount)           AS gross_payments,
    SUM(CASE WHEN p.payment_status = 'refunded' THEN p.amount ELSE 0 END) AS refunded,
    SUM(CASE WHEN p.payment_status = 'settled'  THEN p.amount ELSE 0 END)
    - SUM(CASE WHEN p.payment_status = 'refunded' THEN p.amount ELSE 0 END) AS net_revenue
FROM customers c
JOIN invoices i  ON i.customer_id = c.id
JOIN payments p  ON p.invoice_id  = i.id
WHERE c.id = :customer_id
GROUP BY c.id, c.company_name;
```

> **Rule:** Net revenue = settled payments minus refunded payments. Do not simply exclude refunds; they must be actively subtracted.

### 5.5 At-Risk Customer Identification

A customer is **At-Risk** when ALL of the following are true:
1. They have at least one `payments.payment_status = 'failed'` in the last 30 days.
2. They have zero `payments.payment_status = 'settled'` in the same 30-day window.
3. Their `customers.account_status = 'active'` (i.e., they haven't already churned).

```sql
-- At-Risk customers
SELECT DISTINCT c.id, c.company_name
FROM customers c
JOIN invoices i ON i.customer_id = c.id
JOIN payments p ON p.invoice_id = i.id
WHERE c.account_status = 'active'
  AND p.payment_status = 'failed'
  AND p.attempted_at >= DATE_SUB(NOW(), INTERVAL 30 DAY)
  AND c.id NOT IN (
      SELECT DISTINCT i2.customer_id
      FROM invoices i2
      JOIN payments p2 ON p2.invoice_id = i2.id
      WHERE p2.payment_status = 'settled'
        AND p2.attempted_at >= DATE_SUB(NOW(), INTERVAL 30 DAY)
  );
```

### 5.6 Payment Retry Policy

When a payment fails, a retry is automatically scheduled. The retry schedule is stored in `payment_retries`. The system retries at +3 days, +7 days, and +14 days. After the third failed retry, the subscription moves to `past_due`. After 14 additional days in `past_due`, it is auto-cancelled.

> **Rule:** When a business user asks "why does this customer show as past_due?", the answer is almost always in `payment_retries` joined with `payments`. Do not use `payments` alone to diagnose collection issues.

---

## 6. Invoice Definitions

### 6.1 Invoice Types

| `invoice_type` | Description | Triggered By |
|---|---|---|
| `'subscription'` | Regular monthly/annual billing for a product subscription | Billing cycle renewal |
| `'seat_overage'` | Charge for seats exceeding plan limit | Nightly seat-count job |
| `'api_overage'` | Charge for API calls exceeding monthly limit | Real-time usage monitoring |
| `'professional_services'` | Custom project work (implementation, migration, consulting) | CS/Sales-driven order |
| `'penalty'` | Late payment fee or compliance fine | Finance team or automated |

### 6.2 Invoice Status

| Status | Meaning |
|---|---|
| `'draft'` | Created but not yet sent to customer |
| `'sent'` | Emailed to customer; awaiting payment |
| `'paid'` | At least one payment with `status = 'settled'` covers the full `total_amount` |
| `'partially_paid'` | Settled payments cover only part of `total_amount` |
| `'overdue'` | `due_date < CURDATE()` AND `status NOT IN ('paid')` |
| `'void'` | Cancelled invoice (e.g., billing error) |

> **Rule:** An invoice is **overdue** only if it is past its due date AND not fully paid. Always use `invoices.due_date < CURDATE() AND invoices.status NOT IN ('paid', 'void')` — do not rely on a separate `is_overdue` flag.

---

## 7. Key Table Relationships

```
products (id)
  └── plans (product_id → products.id)
        └── customer_product_subscriptions (plan_id → plans.id)
              ├── customers (id)
              │     ├── customer_product_subscriptions (customer_id → customers.id)
              │     ├── users                          (customer_id → customers.id)
              │     ├── invoices                       (customer_id → customers.id)
              │     └── orders                         (customer_id → customers.id)
              ├── invoices (subscription_id → customer_product_subscriptions.id)
              │     └── payments (invoice_id → invoices.id)
              │           └── payment_retries (payment_id → payments.id)
              └── user_product_access (subscription_id → customer_product_subscriptions.id)
                    └── users (user_id → users.id)

product_feature_usage (customer_id, product_id → products.id)
```

### Join Cheat Sheet for Common Reports

| Report | Tables to Join | Key Filters |
|---|---|---|
| All products a customer uses | `customers → customer_product_subscriptions → products` | `cps.status = 'active'` |
| How much a customer paid | `customers → invoices → payments` | `payment_status = 'settled'` |
| Which customers haven't paid | `customers → invoices → payments` | `invoice.status = 'overdue'` |
| MRR by product | `customer_product_subscriptions → products` | `cps.status = 'active'`, exclude trial |
| Enterprise customers on PAYMENTS product | `customers → cps → plans → products` | `plans.tier IN ('enterprise','custom')`, `products.code = 'PAYMENTS'` |
| Customers over API limit | `customer_product_subscriptions` | `api_calls_used > api_calls_limit` |
| Users per product per customer | `customers → users → user_product_access → cps` | `access_status = 'granted'` |
| Failed payments in last 30 days | `customers → invoices → payments` | `payment_status = 'failed'`, date filter |
| Seat overage accounts | `customer_product_subscriptions → plans` | `seats_used > plans.max_seats` |
| At-risk customers | See §5.5 | Combined payment fail + no settle logic |

---

## 8. Business Scenarios & Complex Rules

### 8.1 Scenario: Customer Subscribed to Multiple Products

**Business question:** "Which customers subscribe to both the PAYMENTS and RISK products, and what is their combined MRR?"

**Logic:**
1. Find customers with an active subscription to `products.code = 'PAYMENTS'`.
2. From that set, find those also with an active subscription to `products.code = 'RISK'`.
3. Sum `mrr` from both subscriptions per customer.

> **Warning:** A single `JOIN` on `customer_product_subscriptions` will return two rows per customer (one per product). Use `GROUP BY customer_id HAVING COUNT(DISTINCT product.code) = 2` or a self-join approach.

---

### 8.2 Scenario: Customer Made Payments but Product Is Still Past-Due

**How this happens:** A customer may have made a partial payment (settling part of an invoice), but the subscription transitions to `past_due` because the full invoice amount was not covered. In this case:
- `payments` will show a `settled` record for the partial amount.
- `invoices.status` will remain `'partially_paid'` → then `'overdue'`.
- `customer_product_subscriptions.status` will transition to `'past_due'`.

**Rule:** Do not conclude that a `past_due` subscription means the customer has made **no** payments. Always inspect `payments` joined with `invoices` to get the actual payment history before acting on a `past_due` flag.

---

### 8.3 Scenario: Customer Cancelled One Product but Is Still Active on Another

**Example:** A customer cancels their ANALYTICS subscription but retains an active PAYMENTS subscription.
- `customer_product_subscriptions` will have one row with `status = 'cancelled'` (ANALYTICS) and one with `status = 'active'` (PAYMENTS).
- `customers.account_status` remains `'active'`.
- This customer should NOT appear in churn reports. They should appear in "partial-churn" or "product-churn" reports.

**Rule:** Churn at the product level is tracked in `customer_product_subscriptions.status`. Churn at the account level is `customers.account_status = 'churned'`. These are not interchangeable.

---

### 8.4 Scenario: What Products Did a Churned Customer Use?

Historical subscriptions are never deleted. Even after a customer churns:
- `customer_product_subscriptions` rows remain with `status = 'cancelled'`.
- `payments` and `invoices` rows are retained for 7 years (regulatory requirement).

**Rule:** To find what products a churned customer used, do NOT filter on `status = 'active'`. Use `WHERE cps.customer_id = :id` without a status filter, then `GROUP BY products.code`.

---

## 9. Common Pitfalls

- **Do not** filter `customer_product_subscriptions.status = 'active'` alone — always also check `end_date >= CURDATE()`, `trial_end`, and the parent `customers.account_status`.
- **Do not** use `'enterprise'` tier alone to identify enterprise customers — always include `'custom'` tier: `plans.tier IN ('enterprise', 'custom')`.
- **Do not** count `payments.payment_status = 'refunded'` as positive revenue — subtract it explicitly.
- **Do not** sum `mrr` from `past_due` or `trialing` subscriptions in any MRR total.
- **Do not** use `orders` to track subscription payments — use `invoices → payments`. Orders are strictly for one-time purchases.
- **Do not** assume a customer with a failed payment has paid nothing — always check for partial `settled` payments on the same invoice.
- When joining `user_product_access` to `users`, note that `user_id` can be NULL for system-provisioned access slots.
- The `payment_retries` table must be joined when diagnosing why a subscription is `past_due` — never diagnose from `payments` alone.
