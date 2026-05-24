-- ============================================================
--  FinCore Platform — Sample Database
--  Schema: fincore_db
--  Run: mysql -u root -p < sample_db2.sql
-- ============================================================

CREATE DATABASE IF NOT EXISTS fincore_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE fincore_db;

-- 1. products
CREATE TABLE IF NOT EXISTS products (
    id    INT NOT NULL AUTO_INCREMENT,
    code  VARCHAR(50) NOT NULL UNIQUE,
    name  VARCHAR(100) NOT NULL,
    description TEXT,
    PRIMARY KEY (id)
);

INSERT INTO products (code, name, description) VALUES
('ANALYTICS','FinCore Analytics','BI dashboards, reports, data exports'),
('PAYMENTS','FinCore Payments','Payment gateway, reconciliation, settlement'),
('RISK','FinCore Risk','Fraud scoring, compliance screening, alerts'),
('LENDING','FinCore Lending','Loan origination, disbursement, repayment');

-- 2. plans (product-scoped)
CREATE TABLE IF NOT EXISTS plans (
    id                 INT NOT NULL AUTO_INCREMENT,
    product_id         INT NOT NULL,
    name               VARCHAR(100) NOT NULL,
    tier               ENUM('starter','growth','enterprise','custom') NOT NULL,
    price_monthly      DECIMAL(10,2) NOT NULL,
    max_seats          INT NOT NULL,
    data_retention_days INT NOT NULL DEFAULT 90,
    PRIMARY KEY (id),
    CONSTRAINT fk_plan_product FOREIGN KEY (product_id) REFERENCES products(id)
);

INSERT INTO plans (product_id, name, tier, price_monthly, max_seats, data_retention_days) VALUES
(1,'Analytics Starter','starter',99.00,5,90),
(1,'Analytics Growth','growth',499.00,25,180),
(1,'Analytics Enterprise','enterprise',1500.00,200,365),
(2,'Payments Starter','starter',149.00,10,90),
(2,'Payments Growth','growth',599.00,50,180),
(2,'Payments Enterprise','enterprise',2000.00,500,365),
(2,'Payments Custom','custom',5000.00,999,730),
(3,'Risk Starter','starter',199.00,10,90),
(3,'Risk Growth','growth',799.00,50,180),
(3,'Risk Enterprise','enterprise',2500.00,200,365),
(4,'Lending Starter','starter',179.00,10,90),
(4,'Lending Growth','growth',699.00,50,180),
(4,'Lending Enterprise','enterprise',1800.00,200,365);

-- 3. customers
CREATE TABLE IF NOT EXISTS customers (
    id                  INT NOT NULL AUTO_INCREMENT,
    company_name        VARCHAR(255) NOT NULL,
    email               VARCHAR(255) NOT NULL UNIQUE,
    country             VARCHAR(100) NOT NULL DEFAULT 'US',
    account_status      ENUM('active','suspended','churned','pending_kyc') NOT NULL DEFAULT 'active',
    acquisition_channel ENUM('organic','sales_led','partner_referral','migration') NOT NULL DEFAULT 'organic',
    created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
);

INSERT INTO customers (company_name, email, country, account_status, acquisition_channel, created_at) VALUES
('Meridian Bank','billing@meridianbank.com','US','active','sales_led','2024-01-10 09:00:00'),
('Apex Fintech','accounts@apexfintech.com','UK','active','organic','2024-03-15 14:00:00'),
('Cobalt Payments','finance@cobaltpay.com','US','active','partner_referral','2024-05-20 11:00:00'),
('Horizon Capital','ops@horizoncap.com','DE','active','sales_led','2024-06-01 08:00:00'),
('Nimbus Labs','hello@nimbuslabs.io','US','active','organic','2024-08-10 16:00:00'),
('Redwood Financial','billing@redwoodfin.com','CA','suspended','sales_led','2024-09-01 10:00:00'),
('Silverline Corp','admin@silverline.com','US','churned','organic','2024-10-15 12:00:00'),
('Quantum Ventures','cfo@quantumv.com','US','active','migration','2025-01-05 09:00:00'),
('TrueNorth Inc','pay@truenorth.com','US','active','partner_referral','2025-03-20 13:00:00'),
('Onyx Group','finance@onyxgroup.com','UK','pending_kyc','organic','2026-05-10 10:00:00');

-- 4. customer_product_subscriptions
CREATE TABLE IF NOT EXISTS customer_product_subscriptions (
    id              INT NOT NULL AUTO_INCREMENT,
    customer_id     INT NOT NULL,
    product_id      INT NOT NULL,
    plan_id         INT NOT NULL,
    status          ENUM('trialing','active','past_due','paused','cancelled') NOT NULL,
    start_date      DATE NOT NULL,
    end_date        DATE NOT NULL,
    trial_end       DATE NULL,
    seats_used      INT NOT NULL DEFAULT 1,
    mrr             DECIMAL(10,2) NOT NULL,
    api_calls_limit INT NOT NULL DEFAULT 10000,
    api_calls_used  INT NOT NULL DEFAULT 0,
    renewed_at      DATETIME NULL,
    PRIMARY KEY (id),
    CONSTRAINT fk_cps_cust FOREIGN KEY (customer_id) REFERENCES customers(id),
    CONSTRAINT fk_cps_prod FOREIGN KEY (product_id) REFERENCES products(id),
    CONSTRAINT fk_cps_plan FOREIGN KEY (plan_id) REFERENCES plans(id)
);

INSERT INTO customer_product_subscriptions
(customer_id,product_id,plan_id,status,start_date,end_date,trial_end,seats_used,mrr,api_calls_limit,api_calls_used,renewed_at) VALUES
-- Meridian: ANALYTICS Enterprise + PAYMENTS Custom + RISK Enterprise (champion, multi-product, high-value)
(1,1,3,'active','2026-05-01','2026-05-31',NULL,80,1500.00,100000,45000,'2026-05-01 00:00:00'),
(1,2,7,'active','2026-05-01','2026-05-31',NULL,120,5000.00,500000,310000,'2026-05-01 00:00:00'),
(1,3,10,'active','2026-05-01','2026-05-31',NULL,40,2500.00,50000,28000,'2026-05-01 00:00:00'),
-- Apex: PAYMENTS Growth + ANALYTICS Starter
(2,2,5,'active','2026-05-10','2026-06-09',NULL,30,599.00,50000,42000,'2026-05-10 00:00:00'),
(2,1,1,'active','2026-05-10','2026-06-09',NULL,5,99.00,10000,3000,'2026-05-10 00:00:00'),
-- Cobalt: PAYMENTS Enterprise (single-product)
(3,2,6,'active','2026-05-15','2026-06-14',NULL,90,2000.00,200000,185000,'2026-05-15 00:00:00'),
-- Horizon: RISK Enterprise + LENDING Growth (multi-product)
(4,3,10,'active','2026-04-20','2026-05-19',NULL,45,2500.00,50000,51000,'2026-04-20 00:00:00'),
(4,4,12,'active','2026-05-01','2026-05-31',NULL,20,699.00,30000,12000,'2026-05-01 00:00:00'),
-- Nimbus: ANALYTICS Growth (trialing)
(5,1,2,'trialing','2026-05-15','2026-06-14','2026-05-29',3,499.00,25000,800,NULL),
-- Redwood: PAYMENTS Growth (past_due — suspended account)
(6,2,5,'past_due','2026-04-01','2026-04-30',NULL,15,599.00,50000,22000,NULL),
-- Silverline: ANALYTICS Starter + PAYMENTS Starter (both cancelled — churned customer)
(7,1,1,'cancelled','2025-09-01','2025-10-01',NULL,3,99.00,10000,0,NULL),
(7,2,4,'cancelled','2025-09-01','2025-10-01',NULL,5,149.00,10000,0,NULL),
-- Quantum: LENDING Enterprise + PAYMENTS Growth
(8,4,13,'active','2026-05-01','2026-05-31',NULL,60,1800.00,100000,67000,'2026-05-01 00:00:00'),
(8,2,5,'active','2026-05-01','2026-05-31',NULL,25,599.00,50000,31000,'2026-05-01 00:00:00'),
-- TrueNorth: RISK Growth (active) + ANALYTICS cancelled (partial churn)
(9,3,9,'active','2026-05-05','2026-06-04',NULL,18,799.00,30000,15000,'2026-05-05 00:00:00'),
(9,1,1,'cancelled','2025-12-01','2026-01-01',NULL,4,99.00,10000,0,NULL),
-- Onyx: pending_kyc — PAYMENTS Starter (trialing, not billable)
(10,2,4,'trialing','2026-05-10','2026-06-09','2026-05-24',2,149.00,10000,200,NULL);

-- 5. users
CREATE TABLE IF NOT EXISTS users (
    id              INT NOT NULL AUTO_INCREMENT,
    customer_id     INT NOT NULL,
    full_name       VARCHAR(255) NOT NULL,
    email           VARCHAR(255) NOT NULL UNIQUE,
    role            ENUM('owner','admin','member','viewer') NOT NULL DEFAULT 'member',
    is_active       TINYINT(1) NOT NULL DEFAULT 1,
    last_activity_at DATETIME NULL,
    created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT fk_user_cust FOREIGN KEY (customer_id) REFERENCES customers(id)
);

INSERT INTO users (customer_id, full_name, email, role, is_active, last_activity_at, created_at) VALUES
(1,'Sarah Chen','sarah@meridianbank.com','owner',1,'2026-05-23 09:00:00','2024-01-10 09:00:00'),
(1,'James Park','james@meridianbank.com','admin',1,'2026-05-22 14:00:00','2024-02-01 10:00:00'),
(1,'Lisa Wong','lisa@meridianbank.com','member',1,'2026-03-01 11:00:00','2024-03-15 09:00:00'),
(2,'Tom Harris','tom@apexfintech.com','owner',1,'2026-05-23 08:30:00','2024-03-15 14:00:00'),
(2,'Nina Patel','nina@apexfintech.com','member',1,'2026-05-20 16:00:00','2024-04-01 10:00:00'),
(3,'Marcus Cole','marcus@cobaltpay.com','owner',1,'2026-05-22 11:00:00','2024-05-20 11:00:00'),
(4,'Eva Schmidt','eva@horizoncap.com','owner',1,'2026-05-21 16:00:00','2024-06-01 08:00:00'),
(4,'Karl Weber','karl@horizoncap.com','admin',1,'2026-05-19 10:00:00','2024-07-01 09:00:00'),
(5,'Derek Zhao','derek@nimbuslabs.io','owner',1,'2026-05-18 09:00:00','2024-08-10 16:00:00'),
(6,'Amanda Foster','amanda@redwoodfin.com','owner',1,NULL,'2024-09-01 10:00:00'),
(7,'Brian Kelly','brian@silverline.com','owner',0,NULL,'2024-10-15 12:00:00'),
(8,'Priya Sharma','priya@quantumv.com','owner',1,'2026-05-22 13:00:00','2025-01-05 09:00:00'),
(9,'Carlos Ruiz','carlos@truenorth.com','owner',1,'2026-05-17 13:00:00','2025-03-20 13:00:00'),
(10,'Diana Okafor','diana@onyxgroup.com','owner',1,NULL,'2026-05-10 10:00:00');

-- 6. user_product_access
CREATE TABLE IF NOT EXISTS user_product_access (
    id              INT NOT NULL AUTO_INCREMENT,
    user_id         INT NULL,
    subscription_id INT NOT NULL,
    access_status   ENUM('granted','revoked') NOT NULL DEFAULT 'granted',
    granted_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT fk_upa_user FOREIGN KEY (user_id) REFERENCES users(id),
    CONSTRAINT fk_upa_sub FOREIGN KEY (subscription_id) REFERENCES customer_product_subscriptions(id)
);

INSERT INTO user_product_access (user_id, subscription_id, access_status) VALUES
(1,1,'granted'),(1,2,'granted'),(1,3,'granted'),
(2,1,'granted'),(2,2,'granted'),
(3,1,'granted'),
(4,4,'granted'),(4,5,'granted'),
(5,4,'granted'),
(6,6,'granted'),
(7,7,'granted'),(8,7,'granted'),(8,8,'granted'),
(9,9,'granted'),
(10,10,'granted'),
(11,11,'revoked'),(11,12,'revoked'),
(12,13,'granted'),(12,14,'granted'),
(13,15,'granted'),
(14,17,'granted'),
(NULL,2,'granted');

-- 7. invoices
CREATE TABLE IF NOT EXISTS invoices (
    id              INT NOT NULL AUTO_INCREMENT,
    customer_id     INT NOT NULL,
    subscription_id INT NULL,
    invoice_type    ENUM('subscription','seat_overage','api_overage','professional_services','penalty') NOT NULL,
    total_amount    DECIMAL(10,2) NOT NULL,
    status          ENUM('draft','sent','paid','partially_paid','overdue','void') NOT NULL DEFAULT 'sent',
    issued_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    due_date        DATE NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT fk_inv_cust FOREIGN KEY (customer_id) REFERENCES customers(id),
    CONSTRAINT fk_inv_sub FOREIGN KEY (subscription_id) REFERENCES customer_product_subscriptions(id)
);

INSERT INTO invoices (customer_id, subscription_id, invoice_type, total_amount, status, issued_at, due_date) VALUES
-- Meridian (cust 1): 3 subscription invoices + 1 seat overage
(1,1,'subscription',1500.00,'paid','2026-05-01 00:00:00','2026-05-15'),
(1,2,'subscription',5000.00,'paid','2026-05-01 00:00:00','2026-05-15'),
(1,3,'subscription',2500.00,'paid','2026-05-01 00:00:00','2026-05-15'),
(1,NULL,'seat_overage',750.00,'paid','2026-05-05 00:00:00','2026-05-20'),
-- Apex (cust 2): 2 subscription invoices
(2,4,'subscription',599.00,'paid','2026-05-10 00:00:00','2026-05-25'),
(2,5,'subscription',99.00,'paid','2026-05-10 00:00:00','2026-05-25'),
-- Cobalt (cust 3): subscription + api overage
(3,6,'subscription',2000.00,'paid','2026-05-15 00:00:00','2026-05-30'),
(3,6,'api_overage',400.00,'sent','2026-05-20 00:00:00','2026-06-04'),
-- Horizon (cust 4): 2 subscriptions + api overage (over limit on RISK)
(4,7,'subscription',2500.00,'paid','2026-04-20 00:00:00','2026-05-05'),
(4,8,'subscription',699.00,'paid','2026-05-01 00:00:00','2026-05-15'),
(4,7,'api_overage',300.00,'overdue','2026-05-10 00:00:00','2026-05-20'),
-- Nimbus (cust 5): trialing, no invoice yet
-- Redwood (cust 6): past_due subscription + penalty
(6,10,'subscription',599.00,'overdue','2026-04-01 00:00:00','2026-04-15'),
(6,10,'penalty',50.00,'overdue','2026-04-20 00:00:00','2026-05-01'),
-- Silverline (cust 7): old cancelled invoices
(7,11,'subscription',99.00,'paid','2025-09-01 00:00:00','2025-09-15'),
(7,12,'subscription',149.00,'paid','2025-09-01 00:00:00','2025-09-15'),
-- Quantum (cust 8): 2 subscription + professional services
(8,13,'subscription',1800.00,'paid','2026-05-01 00:00:00','2026-05-15'),
(8,14,'subscription',599.00,'paid','2026-05-01 00:00:00','2026-05-15'),
(8,NULL,'professional_services',3500.00,'partially_paid','2026-05-10 00:00:00','2026-05-25'),
-- TrueNorth (cust 9): 1 active subscription
(9,15,'subscription',799.00,'paid','2026-05-05 00:00:00','2026-05-20');

-- 8. payments
CREATE TABLE IF NOT EXISTS payments (
    id              INT NOT NULL AUTO_INCREMENT,
    invoice_id      INT NOT NULL,
    amount          DECIMAL(10,2) NOT NULL,
    payment_status  ENUM('initiated','processing','settled','failed','disputed','refunded','retried') NOT NULL,
    payment_method  VARCHAR(50) DEFAULT 'card',
    attempted_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    settled_at      DATETIME NULL,
    PRIMARY KEY (id),
    CONSTRAINT fk_pay_inv FOREIGN KEY (invoice_id) REFERENCES invoices(id)
);

INSERT INTO payments (invoice_id, amount, payment_status, payment_method, attempted_at, settled_at) VALUES
-- Meridian: all settled
(1,1500.00,'settled','card','2026-05-02 10:00:00','2026-05-02 10:01:00'),
(2,5000.00,'settled','wire','2026-05-02 10:00:00','2026-05-03 09:00:00'),
(3,2500.00,'settled','card','2026-05-02 10:00:00','2026-05-02 10:01:00'),
(4,750.00,'settled','card','2026-05-06 09:00:00','2026-05-06 09:01:00'),
-- Apex: settled
(5,599.00,'settled','card','2026-05-11 08:00:00','2026-05-11 08:01:00'),
(6,99.00,'settled','card','2026-05-11 08:00:00','2026-05-11 08:01:00'),
-- Cobalt: subscription settled, overage not yet paid
(7,2000.00,'settled','card','2026-05-16 10:00:00','2026-05-16 10:01:00'),
-- Horizon: subscriptions settled, overage failed
(9,2500.00,'settled','wire','2026-04-21 09:00:00','2026-04-22 11:00:00'),
(10,699.00,'settled','card','2026-05-02 09:00:00','2026-05-02 09:01:00'),
(11,300.00,'failed','card','2026-05-21 09:00:00',NULL),
-- Redwood: failed payments (at-risk customer)
(12,599.00,'failed','card','2026-04-16 10:00:00',NULL),
(12,599.00,'retried','card','2026-04-19 10:00:00',NULL),
(12,599.00,'failed','card','2026-04-23 10:00:00',NULL),
(12,599.00,'failed','card','2026-05-07 10:00:00',NULL),
-- Silverline: old settled + one refund
(14,99.00,'settled','card','2025-09-02 10:00:00','2025-09-02 10:01:00'),
(15,149.00,'settled','card','2025-09-02 10:00:00','2025-09-02 10:01:00'),
(15,149.00,'refunded','card','2025-10-05 14:00:00',NULL),
-- Quantum: subscriptions settled, pro services partial
(16,1800.00,'settled','wire','2026-05-02 09:00:00','2026-05-03 11:00:00'),
(17,599.00,'settled','card','2026-05-02 09:00:00','2026-05-02 09:01:00'),
(18,2000.00,'settled','wire','2026-05-12 09:00:00','2026-05-13 10:00:00'),
(18,500.00,'processing','wire','2026-05-20 09:00:00',NULL),
-- TrueNorth: settled
(19,799.00,'settled','card','2026-05-06 09:00:00','2026-05-06 09:01:00'),
-- Horizon overage retry
(11,300.00,'retried','card','2026-05-24 09:00:00',NULL);

-- 9. payment_retries
CREATE TABLE IF NOT EXISTS payment_retries (
    id          INT NOT NULL AUTO_INCREMENT,
    payment_id  INT NOT NULL,
    retry_number INT NOT NULL,
    scheduled_at DATETIME NOT NULL,
    attempted_at DATETIME NULL,
    result      ENUM('pending','success','failed') NOT NULL DEFAULT 'pending',
    PRIMARY KEY (id),
    CONSTRAINT fk_retry_pay FOREIGN KEY (payment_id) REFERENCES payments(id)
);

INSERT INTO payment_retries (payment_id, retry_number, scheduled_at, attempted_at, result) VALUES
-- Redwood retries (all failed)
(11,1,'2026-04-19 10:00:00','2026-04-19 10:00:00','failed'),
(13,2,'2026-04-23 10:00:00','2026-04-23 10:00:00','failed'),
(14,3,'2026-05-07 10:00:00','2026-05-07 10:00:00','failed'),
-- Horizon overage retry
(10,1,'2026-05-24 09:00:00','2026-05-24 09:00:00','pending');

-- 10. orders (one-time purchases)
CREATE TABLE IF NOT EXISTS orders (
    id          INT NOT NULL AUTO_INCREMENT,
    customer_id INT NOT NULL,
    description VARCHAR(255) NOT NULL,
    amount      DECIMAL(10,2) NOT NULL,
    status      ENUM('pending','completed','cancelled','refunded') NOT NULL DEFAULT 'pending',
    ordered_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at DATETIME NULL,
    PRIMARY KEY (id),
    CONSTRAINT fk_ord_cust FOREIGN KEY (customer_id) REFERENCES customers(id)
);

INSERT INTO orders (customer_id, description, amount, status, ordered_at, completed_at) VALUES
(1,'Implementation & Onboarding Package',15000.00,'completed','2024-02-01 10:00:00','2024-03-15 10:00:00'),
(1,'Custom Dashboard Development',8000.00,'completed','2026-01-15 09:00:00','2026-02-28 17:00:00'),
(3,'Data Migration from Legacy System',5000.00,'completed','2024-06-01 09:00:00','2024-07-15 17:00:00'),
(4,'Compliance Audit Module',3500.00,'completed','2025-01-10 09:00:00','2025-02-20 17:00:00'),
(6,'Platform Training Workshop',2000.00,'cancelled','2024-10-01 09:00:00',NULL),
(7,'Onboarding Package',1500.00,'refunded','2024-11-01 09:00:00',NULL),
(8,'Legacy Data Migration',6000.00,'completed','2025-02-01 09:00:00','2025-03-15 17:00:00'),
(8,'Custom API Integration',4500.00,'pending','2026-05-15 09:00:00',NULL),
(9,'Risk Module POC',2500.00,'completed','2025-04-01 09:00:00','2025-05-01 17:00:00');

-- 11. product_feature_usage
CREATE TABLE IF NOT EXISTS product_feature_usage (
    id          INT NOT NULL AUTO_INCREMENT,
    customer_id INT NOT NULL,
    product_id  INT NOT NULL,
    feature_name VARCHAR(100) NOT NULL,
    usage_count INT NOT NULL DEFAULT 0,
    usage_date  DATE NOT NULL,
    PRIMARY KEY (id),
    INDEX idx_pfu_cust_prod (customer_id, product_id),
    CONSTRAINT fk_pfu_cust FOREIGN KEY (customer_id) REFERENCES customers(id),
    CONSTRAINT fk_pfu_prod FOREIGN KEY (product_id) REFERENCES products(id)
);

INSERT INTO product_feature_usage (customer_id, product_id, feature_name, usage_count, usage_date) VALUES
(1,1,'dashboard_views',1200,'2026-05-20'),
(1,1,'report_exports',85,'2026-05-20'),
(1,2,'transactions_processed',45000,'2026-05-20'),
(1,3,'fraud_scans',8500,'2026-05-20'),
(2,2,'transactions_processed',12000,'2026-05-20'),
(2,1,'dashboard_views',300,'2026-05-20'),
(3,2,'transactions_processed',62000,'2026-05-20'),
(4,3,'fraud_scans',15000,'2026-05-20'),
(4,4,'loans_originated',230,'2026-05-20'),
(8,4,'loans_originated',890,'2026-05-20'),
(8,2,'transactions_processed',18000,'2026-05-20'),
(9,3,'fraud_scans',4200,'2026-05-20');

SELECT 'fincore_db created and seeded successfully.' AS result;
