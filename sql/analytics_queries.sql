-- ============================================================================
-- E-Commerce Sales, Customer Retention & Churn Analytics - SQL Suite
-- Database: data/processed/ecommerce.db (SQLite)
-- ============================================================================

-- 1. Executive KPI Summary
-- Computes top-line completed revenue, margin, AOV, and return/cancellation rates.
WITH order_totals AS (
    SELECT
        order_id,
        MAX(order_status) AS order_status,
        SUM(net_revenue) AS order_net_revenue,
        SUM(gross_profit) AS order_gross_profit
    FROM fact_sales
    GROUP BY order_id
)
SELECT
    COUNT(*) AS total_orders,
    SUM(CASE WHEN order_status = 'Completed' THEN 1 ELSE 0 END) AS completed_orders,
    ROUND(100.0 * SUM(CASE WHEN order_status = 'Returned' THEN 1 ELSE 0 END) / COUNT(*), 2) AS return_rate_pct,
    ROUND(100.0 * SUM(CASE WHEN order_status = 'Cancelled' THEN 1 ELSE 0 END) / COUNT(*), 2) AS cancel_rate_pct,
    ROUND(SUM(order_net_revenue), 2) AS total_net_revenue,
    ROUND(SUM(order_gross_profit), 2) AS total_gross_profit,
    ROUND(100.0 * SUM(order_gross_profit) / NULLIF(SUM(order_net_revenue), 0), 2) AS gross_margin_pct,
    ROUND(
        SUM(order_net_revenue) / NULLIF(SUM(CASE WHEN order_status = 'Completed' THEN 1 ELSE 0 END), 0),
        2
    ) AS avg_order_value
FROM order_totals;


-- 2. Monthly Revenue, Gross Profit & MoM Growth % (CTEs + LAG Window Function)
WITH monthly_perf AS (
    SELECT
        d.year_month,
        COUNT(DISTINCT CASE WHEN f.is_completed = 1 THEN f.order_id END) AS completed_orders,
        COUNT(DISTINCT CASE WHEN f.is_completed = 1 THEN f.customer_id END) AS active_customers,
        ROUND(SUM(f.net_revenue), 2) AS net_revenue,
        ROUND(SUM(f.gross_profit), 2) AS gross_profit
    FROM fact_sales f
    JOIN dim_date d ON f.date_key = d.date_key
    GROUP BY d.year_month
)
SELECT
    year_month,
    completed_orders,
    active_customers,
    net_revenue,
    gross_profit,
    LAG(net_revenue) OVER (ORDER BY year_month) AS prev_month_revenue,
    ROUND(
        100.0 * (net_revenue - LAG(net_revenue) OVER (ORDER BY year_month))
        / NULLIF(LAG(net_revenue) OVER (ORDER BY year_month), 0),
        2
    ) AS mom_growth_pct
FROM monthly_perf
ORDER BY year_month;


-- 3. Product Category Revenue, Margin & Return Rate
SELECT
    p.category,
    COUNT(DISTINCT f.order_id) AS total_orders,
    SUM(CASE WHEN f.is_completed = 1 THEN f.quantity ELSE 0 END) AS units_sold,
    ROUND(SUM(f.net_revenue), 2) AS net_revenue,
    ROUND(SUM(f.gross_profit), 2) AS gross_profit,
    ROUND(100.0 * SUM(f.gross_profit) / NULLIF(SUM(f.net_revenue), 0), 2) AS gross_margin_pct,
    ROUND(100.0 * SUM(f.is_returned) / COUNT(*), 2) AS item_return_rate_pct
FROM fact_sales f
JOIN dim_products p ON f.product_id = p.product_id
GROUP BY p.category
ORDER BY net_revenue DESC;


-- 4. Acquisition Channel Performance & Repeat Buyer Rate
WITH customer_orders AS (
    SELECT
        c.customer_id,
        c.acquisition_channel,
        COUNT(DISTINCT f.order_id) AS completed_orders,
        SUM(f.net_revenue) AS customer_ltv
    FROM dim_customers c
    LEFT JOIN fact_sales f
        ON c.customer_id = f.customer_id
        AND f.is_completed = 1
    GROUP BY c.customer_id, c.acquisition_channel
)
SELECT
    acquisition_channel,
    COUNT(*) AS total_customers,
    SUM(CASE WHEN completed_orders >= 1 THEN 1 ELSE 0 END) AS buying_customers,
    SUM(CASE WHEN completed_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
    ROUND(
        100.0 * SUM(CASE WHEN completed_orders >= 2 THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN completed_orders >= 1 THEN 1 ELSE 0 END), 0),
        2
    ) AS repeat_buyer_rate_pct,
    ROUND(AVG(CASE WHEN completed_orders >= 1 THEN customer_ltv END), 2) AS avg_customer_ltv
FROM customer_orders
GROUP BY acquisition_channel
ORDER BY avg_customer_ltv DESC;


-- 5. Monthly Cohort Retention (First 6 Months Relative Index)
WITH first_purchase AS (
    SELECT
        customer_id,
        strftime('%Y-%m-01', MIN(order_date)) AS cohort_month
    FROM fact_sales
    WHERE is_completed = 1
    GROUP BY customer_id
),
customer_activity AS (
    SELECT DISTINCT
        f.customer_id,
        fp.cohort_month,
        strftime('%Y-%m-01', f.order_date) AS activity_month
    FROM fact_sales f
    JOIN first_purchase fp ON f.customer_id = fp.customer_id
    WHERE f.is_completed = 1
),
cohort_indexed AS (
    SELECT
        cohort_month,
        (
            (CAST(strftime('%Y', activity_month) AS INTEGER) - CAST(strftime('%Y', cohort_month) AS INTEGER)) * 12
            + (CAST(strftime('%m', activity_month) AS INTEGER) - CAST(strftime('%m', cohort_month) AS INTEGER))
        ) AS month_index,
        COUNT(DISTINCT customer_id) AS retained_customers
    FROM customer_activity
    GROUP BY cohort_month, month_index
),
cohort_sizes AS (
    SELECT
        cohort_month,
        retained_customers AS cohort_size
    FROM cohort_indexed
    WHERE month_index = 0
)
SELECT
    ci.cohort_month,
    cs.cohort_size,
    ROUND(100.0 * MAX(CASE WHEN ci.month_index = 0 THEN ci.retained_customers END) / cs.cohort_size, 1) AS m0_pct,
    ROUND(100.0 * MAX(CASE WHEN ci.month_index = 1 THEN ci.retained_customers END) / cs.cohort_size, 1) AS m1_pct,
    ROUND(100.0 * MAX(CASE WHEN ci.month_index = 2 THEN ci.retained_customers END) / cs.cohort_size, 1) AS m2_pct,
    ROUND(100.0 * MAX(CASE WHEN ci.month_index = 3 THEN ci.retained_customers END) / cs.cohort_size, 1) AS m3_pct,
    ROUND(100.0 * MAX(CASE WHEN ci.month_index = 4 THEN ci.retained_customers END) / cs.cohort_size, 1) AS m4_pct,
    ROUND(100.0 * MAX(CASE WHEN ci.month_index = 5 THEN ci.retained_customers END) / cs.cohort_size, 1) AS m5_pct
FROM cohort_indexed ci
JOIN cohort_sizes cs ON ci.cohort_month = cs.cohort_month
WHERE ci.cohort_month <= '2025-07-01'
GROUP BY ci.cohort_month, cs.cohort_size
ORDER BY ci.cohort_month
LIMIT 12;


-- 6. SQL RFM Scoring with NTILE Window Functions
WITH rfm_base AS (
    SELECT
        customer_id,
        CAST(julianday('2025-12-31') - julianday(MAX(order_date)) AS INTEGER) AS recency_days,
        COUNT(DISTINCT order_id) AS frequency,
        ROUND(SUM(net_revenue), 2) AS monetary
    FROM fact_sales
    WHERE is_completed = 1
    GROUP BY customer_id
),
rfm_scores AS (
    SELECT
        customer_id,
        recency_days,
        frequency,
        monetary,
        5 - NTILE(4) OVER (ORDER BY recency_days ASC) AS r_score,
        NTILE(4) OVER (ORDER BY frequency ASC) AS f_score,
        NTILE(4) OVER (ORDER BY monetary ASC) AS m_score
    FROM rfm_base
)
SELECT
    CASE
        WHEN r_score >= 3 AND f_score >= 3 AND m_score >= 3 THEN 'Champions'
        WHEN f_score >= 3 AND r_score >= 2 THEN 'Loyal Customers'
        WHEN r_score <= 2 AND (f_score >= 2 OR m_score >= 3) THEN 'At Risk'
        WHEN r_score = 1 AND f_score = 1 THEN 'Hibernating'
        ELSE 'Potential / Regular'
    END AS rfm_segment,
    COUNT(*) AS customer_count,
    ROUND(AVG(recency_days), 1) AS avg_recency_days,
    ROUND(AVG(frequency), 2) AS avg_frequency,
    ROUND(AVG(monetary), 2) AS avg_monetary,
    ROUND(SUM(monetary), 2) AS total_segment_revenue
FROM rfm_scores
GROUP BY rfm_segment
ORDER BY total_segment_revenue DESC;


-- 7. Top 10 Products by Gross Profit (DENSE_RANK Window Function)
WITH product_perf AS (
    SELECT
        p.product_id,
        p.product_name,
        p.category,
        SUM(CASE WHEN f.is_completed = 1 THEN f.quantity ELSE 0 END) AS units_sold,
        ROUND(SUM(f.net_revenue), 2) AS net_revenue,
        ROUND(SUM(f.gross_profit), 2) AS gross_profit,
        ROUND(100.0 * SUM(f.is_returned) / COUNT(*), 2) AS return_rate_pct
    FROM fact_sales f
    JOIN dim_products p ON f.product_id = p.product_id
    GROUP BY p.product_id, p.product_name, p.category
)
SELECT
    DENSE_RANK() OVER (ORDER BY gross_profit DESC) AS profit_rank,
    product_id,
    product_name,
    category,
    units_sold,
    net_revenue,
    gross_profit,
    return_rate_pct
FROM product_perf
ORDER BY profit_rank
LIMIT 10;

