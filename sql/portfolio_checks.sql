-- Run against data/processed/ecommerce.db after python run_pipeline.py.
-- The return denominator includes every distinct order in each category.
SELECT p.category,
       ROUND(SUM(f.net_revenue), 2) AS revenue,
       ROUND(SUM(f.gross_profit), 2) AS gross_profit,
       ROUND(100.0 * SUM(f.gross_profit) / NULLIF(SUM(f.net_revenue), 0), 2) AS margin_pct,
       ROUND(100.0 * COUNT(DISTINCT CASE WHEN f.is_returned = 1 THEN f.order_id END)
             / NULLIF(COUNT(DISTINCT f.order_id), 0), 2) AS returned_order_pct
FROM fact_sales AS f
JOIN dim_products AS p ON f.product_id = p.product_id
GROUP BY p.category
ORDER BY gross_profit DESC;
