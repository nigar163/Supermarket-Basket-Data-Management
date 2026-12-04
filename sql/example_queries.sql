-- Example SQL queries for the Supermarket Basket database.
-- Run any of them with:  sqlite3 data/supermarket.db < sql/example_queries.sql
-- or paste one into DB Browser for SQLite. Dates are stored as ISO text (yyyy-mm-dd).

-- Q1. Table sizes
-- Count how many rows exist in each main table.
SELECT (SELECT COUNT(*) FROM members) AS members, (SELECT COUNT(*) FROM items) AS items,
       (SELECT COUNT(*) FROM transactions) AS baskets, (SELECT COUNT(*) FROM basket_items) AS basket_lines;

-- Q2. Top 10 items by units purchased
-- Add quantities together for every item.
SELECT i.item_name, SUM(b.quantity) AS units, COUNT(*) AS baskets
FROM basket_items b JOIN items i ON i.item_id = b.item_id
GROUP BY i.item_id ORDER BY units DESC, i.item_name LIMIT 10;

-- Q3. Least purchased items
-- Group the basket rows by item and sort from smallest to largest.
SELECT i.item_name, SUM(b.quantity) AS units
FROM basket_items b JOIN items i ON i.item_id = b.item_id
GROUP BY i.item_id ORDER BY units ASC, i.item_name LIMIT 10;

-- Q4. Most active members (number of baskets)
-- Count transactions for each member and show the largest counts first.
SELECT member_id, COUNT(*) AS baskets FROM transactions
GROUP BY member_id ORDER BY baskets DESC, member_id LIMIT 10;

-- Q5. Search by member: all baskets for member 1808
-- Join transaction and item tables, then combine item names into one text value.
SELECT t.transaction_id, t.purchase_date, GROUP_CONCAT(i.item_name, ', ') AS items
FROM transactions t JOIN basket_items b ON b.transaction_id = t.transaction_id
JOIN items i ON i.item_id = b.item_id
WHERE t.member_id = 1808 GROUP BY t.transaction_id ORDER BY t.purchase_date;

-- Q6. Search by date range: baskets during December 2015
-- ISO date strings can be compared directly between these dates.
SELECT COUNT(*) AS baskets FROM transactions
WHERE purchase_date BETWEEN '2015-12-01' AND '2015-12-31';

-- Q7. Monthly basket activity
-- Take the first seven characters of each date to get yyyy-mm.
SELECT substr(purchase_date, 1, 7) AS month, COUNT(*) AS baskets
FROM transactions GROUP BY month ORDER BY month;

-- Q8. Basket size distribution (different items per basket)
-- First count item lines inside each basket, then count baskets of each size.
SELECT size AS basket_size, COUNT(*) AS baskets FROM (
    SELECT transaction_id, COUNT(*) AS size FROM basket_items GROUP BY transaction_id)
GROUP BY size ORDER BY size;

-- Q9. Filter by basket size: baskets with 6 or more different items
-- HAVING filters the grouped results after COUNT is calculated.
SELECT transaction_id, COUNT(*) AS different_items FROM basket_items
GROUP BY transaction_id HAVING COUNT(*) >= 6 ORDER BY different_items DESC LIMIT 5;

-- Q10. Common item combinations (self-join): pairs bought together most often
-- Join basket_items to itself so that every pair from one basket is considered.
SELECT a.item_name AS item_a, c.item_name AS item_b, COUNT(*) AS baskets_together
FROM basket_items x JOIN basket_items y
     ON x.transaction_id = y.transaction_id AND x.item_id < y.item_id
JOIN items a ON a.item_id = x.item_id JOIN items c ON c.item_id = y.item_id
GROUP BY x.item_id, y.item_id ORDER BY baskets_together DESC LIMIT 10;

-- Q11. "Customers who bought whole milk also bought ..."
-- Find other items on the same transaction as whole milk.
SELECT i.item_name, COUNT(*) AS baskets_together
FROM basket_items m
JOIN items mi ON mi.item_id = m.item_id AND mi.item_name = 'whole milk'
JOIN basket_items o ON o.transaction_id = m.transaction_id AND o.item_id <> m.item_id
JOIN items i ON i.item_id = o.item_id
GROUP BY i.item_id ORDER BY baskets_together DESC LIMIT 5;

-- Q12. Repeat purchasers: members with baskets on 5 or more different days
-- Transactions already contain one basket per member and date.
SELECT COUNT(*) AS repeat_members FROM (
    SELECT member_id FROM transactions GROUP BY member_id HAVING COUNT(*) >= 5);

-- Q13. Index check: the member lookup uses an index (no full table scan)
-- EXPLAIN QUERY PLAN shows how SQLite plans to execute this search.
EXPLAIN QUERY PLAN SELECT * FROM transactions WHERE member_id = 1808;

-- Q14. CRUD examples (wrapped in a transaction and rolled back so the data stays unchanged)
-- BEGIN starts the example transaction.
BEGIN;
-- IGNORE prevents an error if the example member already exists.
INSERT OR IGNORE INTO members(member_id) VALUES (99999);
INSERT INTO transactions(member_id, purchase_date) VALUES (99999, '2015-12-31');
INSERT INTO basket_items(transaction_id, item_id, quantity)
  SELECT last_insert_rowid(), item_id, 2 FROM items WHERE item_name = 'whole milk';          -- CREATE
UPDATE basket_items SET quantity = 3
  WHERE transaction_id = (SELECT transaction_id FROM transactions WHERE member_id = 99999);  -- UPDATE
SELECT * FROM basket_items WHERE transaction_id =
  (SELECT transaction_id FROM transactions WHERE member_id = 99999);                         -- READ
DELETE FROM basket_items WHERE transaction_id =
  (SELECT transaction_id FROM transactions WHERE member_id = 99999);                         -- DELETE
ROLLBACK;
