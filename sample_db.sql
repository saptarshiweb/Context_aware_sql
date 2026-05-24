-- ============================================================
--  Context-Aware SQL Generator — Sample Database
--  Schema: saas_db
--
--  Business domain: a SaaS subscription platform
--  Run this against your local MySQL instance:
--    mysql -u root -p < sample_db.sql
-- ============================================================

-- ── Create & use the database ─────────────────────────────────────────────────
CREATE DATABASE IF NOT EXISTS saas_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE saas_db;

-- ── 1. plans ──────────────────────────────────────────────────────────────────
--  Defines the subscription tiers available to customers.
--  Business rule (see Confluence "Subscription Plans" page):
--    • tier = 'enterprise'  ← Enterprise Plan (≥ $500/mo)
--    • tier = 'pro'         ← Pro Plan ($99–$499/mo)
--    • tier = 'starter'     ← Starter Plan (< $99/mo)
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS plans (
    id              INT           NOT NULL AUTO_INCREMENT,
    name            VARCHAR(100)  NOT NULL,
    tier            ENUM('starter','pro','enterprise') NOT NULL,
    price_monthly   DECIMAL(10,2) NOT NULL,
    max_seats       INT           NOT NULL COMMENT 'Max user seats allowed per account',
    PRIMARY KEY (id)
);

INSERT INTO plans (name, tier, price_monthly, max_seats) VALUES
    ('Starter',    'starter',    29.00,   5),
    ('Pro',        'pro',        149.00,  25),
    ('Business',   'pro',        399.00,  100),
    ('Enterprise', 'enterprise', 999.00,  999),
    ('Enterprise+','enterprise', 2499.00, 999);


-- ── 2. customers ─────────────────────────────────────────────────────────────
--  One row per paying account (company or individual).
--  Business rule (see Confluence "Customer Definitions" page):
--    • An "Enterprise Customer" is any customer whose current plan tier
--      is 'enterprise'.
--    • A "Churned Customer" has account_status = 'cancelled'.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS customers (
    id              INT           NOT NULL AUTO_INCREMENT,
    company_name    VARCHAR(255)  NOT NULL,
    email           VARCHAR(255)  NOT NULL UNIQUE,
    country         VARCHAR(100)  NOT NULL DEFAULT 'US',
    account_status  ENUM('active','suspended','cancelled') NOT NULL DEFAULT 'active',
    created_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
);

INSERT INTO customers (company_name, email, country, account_status, created_at) VALUES
    ('Acme Corp',         'billing@acme.com',        'US', 'active',    '2023-01-15 09:00:00'),
    ('Globex Solutions',  'accounts@globex.com',     'UK', 'active',    '2023-03-22 14:30:00'),
    ('Initech Ltd',       'finance@initech.com',     'US', 'cancelled', '2023-05-10 11:00:00'),
    ('Umbrella Inc',      'billing@umbrella.com',    'DE', 'active',    '2023-07-01 08:00:00'),
    ('Stark Industries',  'tony@stark.com',          'US', 'active',    '2023-08-19 16:45:00'),
    ('Wayne Enterprises', 'bruce@wayne.com',         'US', 'active',    '2023-09-05 10:00:00'),
    ('Pied Piper',        'richard@piedpiper.com',   'US', 'suspended', '2023-11-01 12:00:00'),
    ('Dunder Mifflin',    'michael@dundermifflin.com','US','active',    '2024-01-10 09:00:00'),
    ('Vandelay Industries','art@vandelay.com',       'US', 'active',    '2024-02-14 13:00:00'),
    ('Bluth Company',     'gob@bluth.com',           'US', 'cancelled', '2024-03-20 10:30:00');


-- ── 3. subscriptions ─────────────────────────────────────────────────────────
--  Tracks each billing period for a customer.
--  Business rule (see Confluence "Active Subscription Definition" page):
--    • An "Active Subscription" is a subscription where:
--        status = 'active'
--        AND end_date >= CURDATE()          (not expired)
--        AND (trial_end IS NULL OR trial_end < CURDATE())  (trial has ended)
--    • A subscription in trial is NOT considered "active" for revenue purposes.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS subscriptions (
    id              INT           NOT NULL AUTO_INCREMENT,
    customer_id     INT           NOT NULL,
    plan_id         INT           NOT NULL,
    status          ENUM('trialing','active','past_due','cancelled','paused') NOT NULL,
    start_date      DATE          NOT NULL,
    end_date        DATE          NOT NULL  COMMENT 'Current billing period end',
    trial_end       DATE          NULL      COMMENT 'NULL if no trial',
    seats_used      INT           NOT NULL DEFAULT 1,
    mrr             DECIMAL(10,2) NOT NULL  COMMENT 'Monthly Recurring Revenue for this sub',
    renewed_at      DATETIME      NULL      COMMENT 'Last successful renewal timestamp',
    PRIMARY KEY (id),
    CONSTRAINT fk_sub_customer FOREIGN KEY (customer_id) REFERENCES customers(id),
    CONSTRAINT fk_sub_plan     FOREIGN KEY (plan_id)     REFERENCES plans(id)
);

INSERT INTO subscriptions
    (customer_id, plan_id, status, start_date, end_date, trial_end, seats_used, mrr, renewed_at)
VALUES
    -- Acme Corp → Enterprise (active, renewed recently)
    (1, 4, 'active',    '2026-05-01', '2026-05-31', NULL, 45, 999.00,  '2026-05-01 00:00:00'),
    -- Globex → Enterprise+ (active)
    (2, 5, 'active',    '2026-05-10', '2026-06-09', NULL, 90, 2499.00, '2026-05-10 00:00:00'),
    -- Initech → Cancelled (churned)
    (3, 2, 'cancelled', '2025-12-01', '2026-01-01', NULL, 5,  149.00,  NULL),
    -- Umbrella → Pro Business (active)
    (4, 3, 'active',    '2026-05-15', '2026-06-14', NULL, 20, 399.00,  '2026-05-15 00:00:00'),
    -- Stark → Enterprise (active, renewed 30 days ago)
    (5, 4, 'active',    '2026-04-23', '2026-05-23', NULL, 60, 999.00,  '2026-04-23 00:00:00'),
    -- Wayne → Enterprise+ (active)
    (6, 5, 'active',    '2026-05-20', '2026-06-19', NULL, 80, 2499.00, '2026-05-20 00:00:00'),
    -- Pied Piper → Pro, suspended / past_due
    (7, 2, 'past_due',  '2026-04-01', '2026-04-30', NULL, 8,  149.00,  NULL),
    -- Dunder Mifflin → Starter (active, in trial)
    (8, 1, 'trialing',  '2026-05-15', '2026-06-14', '2026-05-29', 2, 29.00, NULL),
    -- Vandelay → Pro (active)
    (9, 2, 'active',    '2026-05-01', '2026-05-31', NULL, 10, 149.00,  '2026-05-01 00:00:00'),
    -- Bluth Company → Cancelled
    (10,1, 'cancelled', '2026-01-01', '2026-02-01', NULL, 1,  29.00,   NULL);


-- ── 4. users ──────────────────────────────────────────────────────────────────
--  Individual seat holders within a customer account.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    id              INT           NOT NULL AUTO_INCREMENT,
    customer_id     INT           NOT NULL,
    full_name       VARCHAR(255)  NOT NULL,
    email           VARCHAR(255)  NOT NULL UNIQUE,
    role            ENUM('owner','admin','member','viewer') NOT NULL DEFAULT 'member',
    is_active       TINYINT(1)    NOT NULL DEFAULT 1,
    last_login_at   DATETIME      NULL,
    created_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT fk_user_customer FOREIGN KEY (customer_id) REFERENCES customers(id)
);

INSERT INTO users (customer_id, full_name, email, role, is_active, last_login_at, created_at) VALUES
    (1, 'Alice Johnson',   'alice@acme.com',         'owner',  1, '2026-05-22 09:00:00', '2023-01-15 09:00:00'),
    (1, 'Bob Smith',       'bob@acme.com',            'admin',  1, '2026-05-21 14:00:00', '2023-02-01 10:00:00'),
    (2, 'Carol White',     'carol@globex.com',        'owner',  1, '2026-05-23 08:30:00', '2023-03-22 14:30:00'),
    (4, 'Dave Brown',      'dave@umbrella.com',       'owner',  1, '2026-05-20 11:00:00', '2023-07-01 08:00:00'),
    (5, 'Eve Davis',       'eve@stark.com',           'owner',  1, '2026-05-19 16:00:00', '2023-08-19 16:45:00'),
    (6, 'Frank Miller',    'frank@wayne.com',         'owner',  1, '2026-05-22 10:00:00', '2023-09-05 10:00:00'),
    (8, 'George Wilson',   'george@dundermifflin.com','owner',  1, '2026-05-18 09:00:00', '2024-01-10 09:00:00'),
    (9, 'Hannah Moore',    'hannah@vandelay.com',     'owner',  1, '2026-05-17 13:00:00', '2024-02-14 13:00:00'),
    (9, 'Ivan Taylor',     'ivan@vandelay.com',       'member', 1, '2026-05-10 11:00:00', '2024-03-01 09:00:00'),
    (1, 'Jane Wilson',     'jane@acme.com',           'viewer', 0, NULL,                   '2023-06-01 10:00:00');


-- ── 5. orders ─────────────────────────────────────────────────────────────────
--  One-time purchases / add-ons (not recurring subscriptions).
--  Business rule (see Confluence "Revenue Recognition" page):
--    • Only orders with status = 'paid' are counted as recognised revenue.
--    • Orders with status = 'refunded' must be excluded from all revenue reports.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS orders (
    id              INT           NOT NULL AUTO_INCREMENT,
    customer_id     INT           NOT NULL,
    description     VARCHAR(255)  NOT NULL,
    amount          DECIMAL(10,2) NOT NULL,
    status          ENUM('pending','paid','refunded','failed') NOT NULL DEFAULT 'pending',
    ordered_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    paid_at         DATETIME      NULL,
    PRIMARY KEY (id),
    CONSTRAINT fk_order_customer FOREIGN KEY (customer_id) REFERENCES customers(id)
);

INSERT INTO orders (customer_id, description, amount, status, ordered_at, paid_at) VALUES
    (1, 'Professional Services — Q1 2026',  2500.00, 'paid',     '2026-01-10 10:00:00', '2026-01-10 10:05:00'),
    (1, 'Extra Storage Add-on (500 GB)',      200.00, 'paid',     '2026-03-15 14:00:00', '2026-03-15 14:02:00'),
    (2, 'Custom Integration Fee',           5000.00, 'paid',     '2026-02-20 09:00:00', '2026-02-20 09:10:00'),
    (3, 'Onboarding Package',                500.00, 'refunded', '2025-12-05 11:00:00', NULL),
    (5, 'Priority Support Contract',        1200.00, 'paid',     '2026-04-01 08:00:00', '2026-04-01 08:30:00'),
    (6, 'Implementation Services',          8000.00, 'paid',     '2026-04-15 10:00:00', '2026-04-15 10:15:00'),
    (9, 'API Rate Limit Increase',           300.00, 'paid',     '2026-05-05 13:00:00', '2026-05-05 13:01:00'),
    (4, 'Data Migration Service',           1500.00, 'pending',  '2026-05-20 09:00:00', NULL),
    (7, 'Overdue Invoice — Feb 2026',        149.00, 'failed',   '2026-02-01 00:00:00', NULL),
    (8, 'Starter Pack Add-on',               49.00, 'paid',     '2026-05-16 12:00:00', '2026-05-16 12:01:00');


-- ── 6. events ─────────────────────────────────────────────────────────────────
--  Product usage events for analytics.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS events (
    id              BIGINT        NOT NULL AUTO_INCREMENT,
    customer_id     INT           NOT NULL,
    user_id         INT           NULL,
    event_type      VARCHAR(100)  NOT NULL,
    properties      JSON          NULL,
    occurred_at     DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    INDEX idx_events_customer   (customer_id),
    INDEX idx_events_occurred   (occurred_at),
    CONSTRAINT fk_event_customer FOREIGN KEY (customer_id) REFERENCES customers(id),
    CONSTRAINT fk_event_user     FOREIGN KEY (user_id)     REFERENCES users(id)
);

INSERT INTO events (customer_id, user_id, event_type, properties, occurred_at) VALUES
    (1, 1, 'login',           '{"ip":"1.2.3.4"}',                    '2026-05-22 09:00:00'),
    (1, 2, 'report_exported', '{"format":"csv","rows":5000}',         '2026-05-21 14:30:00'),
    (2, 3, 'login',           '{"ip":"5.6.7.8"}',                    '2026-05-23 08:30:00'),
    (5, 5, 'api_call',        '{"endpoint":"/v1/data","status":200}', '2026-05-22 16:00:00'),
    (6, 6, 'user_invited',    '{"invited_email":"alfred@wayne.com"}', '2026-05-21 10:00:00'),
    (9, 8, 'login',           '{"ip":"9.10.11.12"}',                 '2026-05-17 13:00:00'),
    (8, 7, 'signup',          '{"plan":"starter","trial":true}',      '2026-05-15 09:00:00'),
    (1, 1, 'api_call',        '{"endpoint":"/v1/export","status":200}','2026-05-20 11:00:00'),
    (4, 4, 'login',           '{"ip":"13.14.15.16"}',                '2026-05-20 11:00:00'),
    (9, 9, 'report_exported', '{"format":"pdf","rows":200}',          '2026-05-10 11:00:00');


-- ── Done ──────────────────────────────────────────────────────────────────────
SELECT 'saas_db created and seeded successfully.' AS result;
