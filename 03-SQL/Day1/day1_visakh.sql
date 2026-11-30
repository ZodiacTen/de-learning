-- Q1: List every table in Northwind that has a **composite primary key**. *(Hint: `pg_constraint`, `conkey`)*
	SELECT conrelid::regclass AS table_name,
	       pg_get_constraintdef(oid) AS primary_key
	FROM pg_constraint
	WHERE contype = 'p' -- primary keys
	  AND connamespace = 'public'::regnamespace
	  AND array_length(conkey, 1) > 1
	ORDER BY 1;
	-- rows: 3
	
	/*SELECT conrelid::regclass, contype, conkey,
	       array_length(conkey, 1) AS key_columns
	FROM pg_constraint
	WHERE connamespace = 'public'::regnamespace
	ORDER BY 1;
	
	I searched the constraint catalog for primary keys in the public schema and kept those with more than one column.
	*/

--Q2: Which tables hold a foreign key that references products?

	SELECT conrelid::regclass AS child_table, conname AS fk_name
	FROM pg_constraint
	WHERE contype = 'f'
	  AND confrelid = 'public.products'::regclass;
	-- rows: 1
	
	/*SELECT 'public.products'::regclass::oid  AS table_id,
	       'public'::regnamespace::oid       AS schema_id;
	*/

-- Q3: In your own words (as a SQL comment), name the relationship type between:
       -- customers → orders
       --orders ↔ products
       --employees → employees

		/* customers -> orders   : One-to-many. One customer can place many orders.
		-- orders <-> products   : Many-to-many, One order has many products, and one product appears in many orders - order_details.
		-- employees -> employees: Self-referencing one-to-many.*/

-- Part B: Filtering, Sorting, NULLs
--Q4: List the distinct cities in Germany where customers are located, alphabetically.
	SELECT DISTINCT city
	FROM customers
	WHERE country = 'Germany'
	ORDER BY city;
	-- rows: 11


-- Q5: Show the top 5 most expensive products that are not discontinued.
	SELECT product_name, unit_price
	FROM products
	WHERE discontinued = 0
	ORDER BY unit_price DESC
	LIMIT 5;
	-- rows: 5

-- Q6: Find products priced between 15 and 25 whose name contains "ch" in any case.
	SELECT product_name, unit_price
	FROM products
	WHERE unit_price BETWEEN 15 AND 25
	  AND product_name ILIKE '%ch%';
	-- rows: 6

--Q7: List customers with no fax number, showing the text No Fax instead of NULL.
	SELECT company_name, COALESCE(fax, 'No Fax') AS fax
	FROM customers
	WHERE fax IS NULL;
	-- rows: 22

--Part C: CASE, Strings, Dates
--Q8: Classify every product as Out of stock (stock = 0), Reorder (stock ≤ reorder level) or OK.
	SELECT product_name, units_in_stock, reorder_level,
	       CASE
	           WHEN units_in_stock = 0 THEN 'Out of stock'
	           WHEN units_in_stock <= reorder_level THEN 'Reorder'
	           ELSE 'OK'
	       END AS stock_status
	FROM products;
	-- rows: 77

--Q9: Show each employee as First LASTNAME and their years of service as of 1998-12-31, longest first.
	SELECT first_name || ' ' || UPPER(last_name) AS employee,
	       EXTRACT(YEAR FROM AGE(DATE '1998-12-31', hire_date)) AS years_of_service
	FROM employees
	ORDER BY hire_date;
	-- rows: 9


-- Q10: Show the number of orders per month in 1997 using a label like Jan 1997, in calendar order.

	SELECT TO_CHAR(DATE_TRUNC('month', order_date), 'Mon YYYY') AS order_month,
	       COUNT(*) AS order_count
	FROM orders
	WHERE order_date >= '1997-01-01' AND order_date < '1998-01-01'
	GROUP BY DATE_TRUNC('month', order_date)
	ORDER BY DATE_TRUNC('month', order_date);
	-- rows: 12

-- Q11: Average days to ship per shipper (ship_via) for shipped orders only, rounded to 1 decimal.

	SELECT ship_via,
	       ROUND(AVG(shipped_date - order_date), 1) AS avg_days_to_ship
	FROM orders
	WHERE shipped_date IS NOT NULL
	GROUP BY ship_via
	ORDER BY ship_via;
	-- rows: 3

-- Q12: Countries with more than 5 customers.

	SELECT country, COUNT(*) AS customer_count
	FROM customers
	GROUP BY country
	HAVING COUNT(*) > 5
	ORDER BY customer_count DESC;
-- rows: 5

-- Q13: Total freight per ship country in 1998, only where total freight > 1000, highest first.


	SELECT ship_country,
	       ROUND(SUM(freight)::numeric, 2) AS total_freight
	FROM orders
	WHERE order_date >= '1998-01-01' AND order_date < '1999-01-01'
	GROUP BY ship_country
	HAVING SUM(freight) > 1000
	ORDER BY total_freight DESC;
	-- rows: 8

-- Q14: All orders shipped late with the number of days late, worst first.

	SELECT order_id, required_date, shipped_date,
	       shipped_date - required_date AS days_late
	FROM orders
	WHERE shipped_date > required_date
	ORDER BY days_late DESC;
	-- rows: 37
-- Q15: Product count and average price per category, only categories whose average price > 25.

	SELECT category_id,
	       COUNT(*) AS product_count,
	       ROUND(AVG(unit_price)::numeric, 2) AS avg_price
	FROM products
	GROUP BY category_id
	HAVING AVG(unit_price) > 25
	ORDER BY category_id;
	-- rows: 5

-- Part E: Execution Order
--Q16: Why does this query fail? Explain, then fix it.
/*SELECT ship_country, COUNT(*) AS n
FROM orders
WHERE n > 20
GROUP BY ship_country;
*/
	-- It fails because WHERE runs before GROUP BY and SELECT, so the alias n
	-- does not exist yet. An aggregate condition must be written in HAVING.
	SELECT ship_country, COUNT(*) AS n
	FROM orders
	GROUP BY ship_country
	HAVING COUNT(*) > 20;
	-- rows: 13

-- Q17: Using PostgreSQL's DISTINCT ON, show the most expensive product in each category.

	SELECT DISTINCT ON (category_id)
	       category_id, product_name, unit_price
	FROM products
	ORDER BY category_id, unit_price DESC;
	-- rows: 8

