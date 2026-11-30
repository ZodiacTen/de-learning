--1) With INNER and LEFT JOIN, list every merchant with its transaction count and fraud count (is_fraud = true), including merchants with no transactions. Then find merchants with no transactions at all (anti-join: LEFT JOIN ... WHERE t.transaction_id IS NULL).
-- Q1a: INNER JOIN (only merchants that have transactions)
SELECT m.merchant_id,
       COUNT(t.transaction_id) AS transaction_count,
       COUNT(t.transaction_id) FILTER (WHERE t.is_fraud = TRUE) AS fraud_count
FROM merchants m
INNER JOIN transactions t ON t.merchant_id = m.merchant_id
GROUP BY m.merchant_id
ORDER BY transaction_count DESC;
-- rows: 500

-- Q1b: LEFT JOIN (every merchant, including those with none)
SELECT m.merchant_id,
       COUNT(t.transaction_id) AS transaction_count,
       COUNT(t.transaction_id) FILTER (WHERE t.is_fraud = TRUE) AS fraud_count
FROM merchants m
LEFT JOIN transactions t ON t.merchant_id = m.merchant_id
GROUP BY m.merchant_id
ORDER BY transaction_count DESC;
-- rows: 500

-- Q1c: Anti-join (merchants with no transactions)
SELECT m.merchant_id
FROM merchants m
LEFT JOIN transactions t ON t.merchant_id = m.merchant_id
WHERE t.transaction_id IS NULL
ORDER BY m.merchant_id;
-- rows: 0

/*
-- Q1a rows: 500
-- Q1b rows: 500
-- Q1c rows: 0
-- All 500 merchants have at least one transaction, so INNER JOIN and
-- LEFT JOIN return the same merchants and the anti-join returns no rows.
*/

--2) 2) Join transactions to a derived table of average amount per merchant category, and return transactions more than 2x their category average, highest first.
-- Q2: Transactions more than 2x their category average
SELECT t.transaction_id,
       m.category,
       t.amount,
       ROUND(c.avg_amount::numeric, 2) AS category_avg
FROM transactions t
JOIN merchants m ON m.merchant_id = t.merchant_id
JOIN (SELECT m2.category, AVG(t2.amount) AS avg_amount
      FROM transactions t2
      JOIN merchants m2 ON m2.merchant_id = t2.merchant_id
      GROUP BY m2.category) c ON c.category = m.category
WHERE t.amount > 2 * c.avg_amount
ORDER BY t.amount DESC;
-- rows: 15

--3) 3) Write three subqueries: a scalar subquery in SELECT (each category's share of total fraud amount), an IN subquery in WHERE (transactions at the 10 merchants with the most fraud), and a correlated EXISTS (merchants with at least one fraud above 1,000).
-- Q3a: Scalar subquery in SELECT (share of total fraud amount)
SELECT m.category,
       SUM(t.amount) AS fraud_amount,
       ROUND((100.0 * SUM(t.amount) /
             (SELECT SUM(amount) FROM transactions
              WHERE is_fraud = TRUE))::numeric, 2) AS share_pct
FROM transactions t
JOIN merchants m ON m.merchant_id = t.merchant_id
WHERE t.is_fraud = TRUE
GROUP BY m.category
ORDER BY share_pct DESC;
-- rows: 10

-- Q3b: IN subquery (transactions at the 10 merchants with most fraud)
SELECT t.transaction_id, t.merchant_id, t.amount, t.is_fraud
FROM transactions t
WHERE t.merchant_id IN (SELECT merchant_id
                        FROM transactions
                        WHERE is_fraud = TRUE
                        GROUP BY merchant_id
                        ORDER BY COUNT(*) DESC, merchant_id
                        LIMIT 10)
ORDER BY t.merchant_id, t.transaction_id;
-- rows: 114

-- Q3c: Correlated EXISTS (merchants with a fraud above 1000)
SELECT m.merchant_id
FROM merchants m
WHERE EXISTS (SELECT 1
              FROM transactions t
              WHERE t.merchant_id = m.merchant_id
                AND t.is_fraud = TRUE
                AND t.amount > 1000)
ORDER BY m.merchant_id;
-- rows: 39

--4) 4) Rewrite one of your subqueries as a CTE (WITH ...) and explain in two sentences which version is easier to read and why.
-- Q4: Q3b rewritten as a CTE
WITH top_fraud_merchants AS (
    SELECT merchant_id
    FROM transactions
    WHERE is_fraud = TRUE
    GROUP BY merchant_id
    ORDER BY COUNT(*) DESC, merchant_id
    LIMIT 10
)
SELECT t.transaction_id, t.merchant_id, t.amount, t.is_fraud
FROM transactions t
JOIN top_fraud_merchants f ON f.merchant_id = t.merchant_id
ORDER BY t.merchant_id, t.transaction_id;
-- rows: 114

-- The CTE version is easier to read because the top 10 list has a clear name and is defined first.
-- The main query is then short, while the IN version makes the reader work through a nested query.