-- Day 3 Assignment: Advanced SQL Programming
-- Name: Visakh | Database: northwind

CREATE SCHEMA IF NOT EXISTS training;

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
