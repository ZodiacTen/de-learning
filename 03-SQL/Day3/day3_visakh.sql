-- Day 3 Assignment: Advanced SQL Programming
-- Name: Visakh | Database: northwind

CREATE SCHEMA IF NOT EXISTS training;

-- ============================================================
-- Part A: CTEs
-- ============================================================

-- Q1: Customers whose total revenue is above the average customer revenue
-- Result: 30 rows
WITH customer_revenue AS (
    SELECT c.customer_id,
           c.company_name,
           SUM(od.unit_price::numeric * od.quantity
               * (1 - od.discount::numeric)) AS total_revenue
    FROM customers c
    JOIN orders o         ON o.customer_id = c.customer_id
    JOIN order_details od ON od.order_id = o.order_id
    GROUP BY c.customer_id, c.company_name
)
SELECT customer_id,
       company_name,
       ROUND(total_revenue, 2) AS total_revenue
FROM customer_revenue
WHERE total_revenue > (SELECT AVG(total_revenue) FROM customer_revenue)
ORDER BY total_revenue DESC;

-- Q2: Everyone who reports to Andrew Fuller (employee_id 2), with level
-- Result: 8 rows
WITH RECURSIVE reporting AS (
    -- Anchor: direct reports
    SELECT employee_id, first_name, last_name, reports_to, 1 AS level
    FROM employees
    WHERE reports_to = 2

    UNION ALL

    -- Recursive: reports of the people found above
    SELECT e.employee_id, e.first_name, e.last_name, e.reports_to, r.level + 1
    FROM employees e
    JOIN reporting r ON e.reports_to = r.employee_id
)
SELECT employee_id, first_name, last_name, reports_to, level
FROM reporting
ORDER BY level, employee_id;

-- ============================================================
-- Part B: Window Functions and Ranking
-- ============================================================

-- Q3: Price, category average and % difference from that average
-- Result: 77 rows
SELECT p.product_id,
       p.product_name,
       c.category_name,
       p.unit_price::numeric AS price,
       ROUND(AVG(p.unit_price::numeric) OVER (PARTITION BY p.category_id), 2) AS category_avg,
       ROUND((p.unit_price::numeric - AVG(p.unit_price::numeric) OVER (PARTITION BY p.category_id))
             / AVG(p.unit_price::numeric) OVER (PARTITION BY p.category_id) * 100, 2) AS pct_diff
FROM products p
JOIN categories c ON c.category_id = p.category_id
ORDER BY c.category_name, p.product_name;

-- Q4: 1997 revenue by month with a running total
-- Result: 12 rows
WITH monthly AS (
    SELECT DATE_TRUNC('month', o.order_date)::date AS month,
           SUM(od.unit_price::numeric * od.quantity * (1 - od.discount::numeric)) AS revenue
    FROM orders o
    JOIN order_details od ON od.order_id = o.order_id
    WHERE o.order_date >= '1997-01-01' AND o.order_date < '1998-01-01'
    GROUP BY 1
)
SELECT month,
       ROUND(revenue, 2) AS revenue,
       ROUND(SUM(revenue) OVER (ORDER BY month), 2) AS running_total
FROM monthly
ORDER BY month;

-- Q5: Rank employees by number of orders (RANK and DENSE_RANK)
-- Result: 9 rows
SELECT e.employee_id,
       e.first_name,
       e.last_name,
       COUNT(o.order_id) AS order_count,
       RANK()       OVER (ORDER BY COUNT(o.order_id) DESC) AS rnk,
       DENSE_RANK() OVER (ORDER BY COUNT(o.order_id) DESC) AS dense_rnk
FROM employees e
LEFT JOIN orders o ON o.employee_id = e.employee_id
GROUP BY e.employee_id, e.first_name, e.last_name
ORDER BY order_count DESC;

-- Q6: Top 3 best-selling products (by quantity) in each category
-- Result: 24 rows (8 categories x 3)
SELECT category_name, product_name, total_qty, rn
FROM (
    SELECT c.category_name,
           p.product_name,
           SUM(od.quantity) AS total_qty,
           ROW_NUMBER() OVER (PARTITION BY c.category_name
                              ORDER BY SUM(od.quantity) DESC) AS rn
    FROM order_details od
    JOIN products p   ON p.product_id = od.product_id
    JOIN categories c ON c.category_id = p.category_id
    GROUP BY c.category_name, p.product_name
) t
WHERE rn <= 3
ORDER BY category_name, rn;

-- ============================================================
-- Part C: LEAD / LAG
-- ============================================================

-- Q7: Days since previous order per customer, gaps greater than 90 days
-- Result: 152 rows
SELECT customer_id, order_id, order_date, prev_order_date, days_gap
FROM (
    SELECT customer_id,
           order_id,
           order_date::date AS order_date,
           LAG(order_date::date) OVER (PARTITION BY customer_id
                                       ORDER BY order_date, order_id) AS prev_order_date,
           order_date::date - LAG(order_date::date) OVER (PARTITION BY customer_id
                                       ORDER BY order_date, order_id) AS days_gap
    FROM orders
) t
WHERE days_gap > 90
ORDER BY days_gap DESC;

-- Q8: Revenue per quarter and change vs the previous quarter
-- Result: 8 rows
WITH quarterly AS (
    SELECT DATE_TRUNC('quarter', o.order_date)::date AS quarter_start,
           SUM(od.unit_price::numeric * od.quantity * (1 - od.discount::numeric)) AS revenue
    FROM orders o
    JOIN order_details od ON od.order_id = o.order_id
    GROUP BY 1
)
SELECT quarter_start,
       ROUND(revenue, 2) AS revenue,
       ROUND(revenue - LAG(revenue) OVER (ORDER BY quarter_start), 2) AS change_vs_prev
FROM quarterly
ORDER BY quarter_start;

-- ============================================================
-- Part D: PIVOT / UNPIVOT
-- ============================================================

-- Q9: Orders by country (rows) and year 1996 / 1997 / 1998 (columns)
-- Result: 5 rows
SELECT ship_country,
       COUNT(*) FILTER (WHERE EXTRACT(YEAR FROM order_date) = 1996) AS "1996",
       COUNT(*) FILTER (WHERE EXTRACT(YEAR FROM order_date) = 1997) AS "1997",
       COUNT(*) FILTER (WHERE EXTRACT(YEAR FROM order_date) = 1998) AS "1998"
FROM orders
WHERE ship_country IN ('USA', 'Germany', 'Brazil', 'France', 'UK')
GROUP BY ship_country
ORDER BY ship_country;

-- Q10: Unpivot home_phone, extension and city into (employee_id, attribute, value)
-- Result: 27 rows (9 employees x 3)
SELECT e.employee_id, v.attribute, v.value
FROM employees e
CROSS JOIN LATERAL (
    VALUES ('home_phone', e.home_phone::text),
           ('extension',  e.extension::text),
           ('city',       e.city::text)
) AS v(attribute, value)
ORDER BY e.employee_id, v.attribute;

-- ============================================================
-- Part E: Views, Materialized Views, Temp Tables
-- ============================================================

-- Q11: View of product sales, then top 10 by revenue
-- Result: 10 rows
CREATE OR REPLACE VIEW training.v_product_sales AS
SELECT p.product_id,
       p.product_name,
       c.category_name,
       SUM(od.quantity) AS units_sold,
       ROUND(SUM(od.unit_price::numeric * od.quantity * (1 - od.discount::numeric)), 2) AS revenue
FROM products p
JOIN categories c     ON c.category_id = p.category_id
JOIN order_details od ON od.product_id = p.product_id
GROUP BY p.product_id, p.product_name, c.category_name;

SELECT * FROM training.v_product_sales ORDER BY revenue DESC LIMIT 10;

-- Q12: Materialized view by ship country and year
-- REFRESH ... CONCURRENTLY needs a UNIQUE index on the materialized view
CREATE MATERIALIZED VIEW IF NOT EXISTS training.mv_country_year AS
SELECT o.ship_country,
       EXTRACT(YEAR FROM o.order_date)::int AS order_year,
       ROUND(SUM(od.unit_price::numeric * od.quantity * (1 - od.discount::numeric)), 2) AS revenue
FROM orders o
JOIN order_details od ON od.order_id = o.order_id
GROUP BY o.ship_country, EXTRACT(YEAR FROM o.order_date)
WITH DATA;

CREATE UNIQUE INDEX IF NOT EXISTS ux_mv_country_year
    ON training.mv_country_year (ship_country, order_year);

REFRESH MATERIALIZED VIEW CONCURRENTLY training.mv_country_year;

-- Check: Germany has 3 rows (one per year)
SELECT * FROM training.mv_country_year WHERE ship_country = 'Germany' ORDER BY order_year;

-- Q13: Temp table of discontinued products with their last order date
-- Result: 10 rows
DROP TABLE IF EXISTS vp_discontinued;
CREATE TEMP TABLE vp_discontinued AS
SELECT p.product_id,
       p.product_name,
       MAX(o.order_date) AS last_order_date
FROM products p
LEFT JOIN order_details od ON od.product_id = p.product_id
LEFT JOIN orders o         ON o.order_id = od.order_id
WHERE p.discontinued = 1
GROUP BY p.product_id, p.product_name;

SELECT * FROM vp_discontinued ORDER BY product_id;

-- Proof: open a 2nd psql session on northwind and run:
--   SELECT * FROM vp_discontinued;
-- Expected: ERROR: relation "vp_discontinued" does not exist
-- A temp table is visible only to the session that created it.

-- ============================================================
-- Part F: Functions and Procedures
-- ============================================================

-- Q14: Function for employee sales in a year, used for 1997
-- Result: 9 rows
CREATE OR REPLACE FUNCTION training.fn_employee_sales(p_emp INT, p_year INT)
RETURNS NUMERIC
LANGUAGE sql
STABLE
AS $$
    SELECT COALESCE(ROUND(SUM(od.unit_price::numeric * od.quantity
                              * (1 - od.discount::numeric)), 2), 0)
    FROM orders o
    JOIN order_details od ON od.order_id = o.order_id
    WHERE o.employee_id = p_emp
      AND EXTRACT(YEAR FROM o.order_date) = p_year;
$$;

SELECT e.employee_id,
       e.first_name,
       e.last_name,
       training.fn_employee_sales(e.employee_id, 1997) AS sales_1997
FROM employees e
ORDER BY sales_1997 DESC;

-- Q15: Procedure to restock a product, with audit
CREATE TABLE IF NOT EXISTS training.stock_audit (
    audit_id    SERIAL PRIMARY KEY,
    product_id  INT NOT NULL,
    qty_added   INT NOT NULL,
    old_stock   INT,
    new_stock   INT,
    changed_at  TIMESTAMP NOT NULL DEFAULT now()
);

CREATE OR REPLACE PROCEDURE training.sp_restock(p_product INT, p_qty INT)
LANGUAGE plpgsql
AS $$
DECLARE
    v_old INT;
BEGIN
    IF p_qty <= 0 THEN
        RAISE EXCEPTION 'Quantity must be greater than 0 (got %)', p_qty;
    END IF;

    SELECT units_in_stock INTO v_old
    FROM products
    WHERE product_id = p_product;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Product % does not exist', p_product;
    END IF;

    UPDATE products
    SET units_in_stock = COALESCE(units_in_stock, 0) + p_qty
    WHERE product_id = p_product;

    INSERT INTO training.stock_audit (product_id, qty_added, old_stock, new_stock)
    VALUES (p_product, p_qty, v_old, COALESCE(v_old, 0) + p_qty);
END;
$$;

-- Test 1: success, then undo with ROLLBACK
BEGIN;
CALL training.sp_restock(1, 10);
SELECT product_id, units_in_stock FROM products WHERE product_id = 1;
SELECT * FROM training.stock_audit;
ROLLBACK;

-- Test 2: error for quantity <= 0 (run each test separately; an error aborts the transaction)
BEGIN;
CALL training.sp_restock(1, 0);
ROLLBACK;

-- Test 3: error for a product that does not exist
BEGIN;
CALL training.sp_restock(9999, 5);
ROLLBACK;

-- ============================================================
-- Part G: Duplicates
-- ============================================================

-- Q16: Create duplicates, find them, delete the extras, confirm the count
DROP TABLE IF EXISTS training.od_copy;
CREATE TABLE training.od_copy AS
SELECT * FROM order_details WHERE order_id < 10260;

INSERT INTO training.od_copy
SELECT * FROM order_details WHERE order_id < 10255;

-- Find duplicate keys
-- Result: 20 duplicate keys
SELECT order_id, product_id, COUNT(*) AS copies
FROM training.od_copy
GROUP BY order_id, product_id
HAVING COUNT(*) > 1
ORDER BY order_id, product_id;

-- Delete the extras, keeping one row per key
DELETE FROM training.od_copy a
USING training.od_copy b
WHERE a.order_id = b.order_id
  AND a.product_id = b.product_id
  AND a.ctid > b.ctid;

-- Confirm the final count
-- Result: 34 rows remain
SELECT COUNT(*) AS final_count FROM training.od_copy;

-- Confirm no duplicates remain (expected: 0 rows)
SELECT order_id, product_id, COUNT(*)
FROM training.od_copy
GROUP BY order_id, product_id
HAVING COUNT(*) > 1;

-- ============================================================
-- Q17: Procedure, trigger and transaction
-- ============================================================

CREATE TABLE IF NOT EXISTS training.price_audit (
    audit_id    SERIAL PRIMARY KEY,
    product_id  INT NOT NULL,
    old_price   NUMERIC(10,2),
    new_price   NUMERIC(10,2),
    changed_at  TIMESTAMP NOT NULL DEFAULT now()
);

-- Trigger function: log every price change
CREATE OR REPLACE FUNCTION training.fn_log_price_change()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    INSERT INTO training.price_audit (product_id, old_price, new_price)
    VALUES (OLD.product_id, OLD.unit_price::numeric, NEW.unit_price::numeric);
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_price_change ON products;
CREATE TRIGGER trg_price_change
AFTER UPDATE OF unit_price ON products
FOR EACH ROW
WHEN (OLD.unit_price IS DISTINCT FROM NEW.unit_price)
EXECUTE FUNCTION training.fn_log_price_change();

-- Procedure: apply a discount percentage to a category, only 0 to 30 allowed
CREATE OR REPLACE PROCEDURE training.sp_apply_discount(p_category INT, p_pct NUMERIC)
LANGUAGE plpgsql
AS $$
BEGIN
    IF p_pct IS NULL OR p_pct < 0 OR p_pct > 30 THEN
        RAISE EXCEPTION 'Discount must be between 0 and 30 (got %)', p_pct;
    END IF;

    UPDATE products
    SET unit_price = ROUND((unit_price * (1 - p_pct / 100))::numeric, 2)
    WHERE category_id = p_category;
END;
$$;

-- Demo 1: valid discount, trigger logs the changes, then ROLLBACK
BEGIN;
CALL training.sp_apply_discount(1, 10);
SELECT product_id, unit_price FROM products WHERE category_id = 1 ORDER BY product_id;
SELECT * FROM training.price_audit ORDER BY audit_id;
ROLLBACK;

-- Demo 2: invalid discount is rejected
BEGIN;
CALL training.sp_apply_discount(1, 50);
ROLLBACK;

-- Check that nothing was kept (expected: 0 rows in the audit table)
SELECT COUNT(*) FROM training.price_audit;

-- Explanation:
-- ROLLBACK undid every change made since BEGIN, so the product prices and the
-- audit rows written by the trigger were both removed together.
-- This guarantees atomicity: the data is either fully changed or left exactly as it was.
