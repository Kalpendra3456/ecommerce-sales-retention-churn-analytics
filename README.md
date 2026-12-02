# E-Commerce Sales, Customer Retention & Churn Analytics

An end-to-end **Data Analytics & Business Intelligence portfolio project** covering raw data ingestion, automated data quality auditing, relational SQL modeling, Star Schema exports for Power BI/Tableau, cohort & RFM segmentation, and leakage-free machine learning churn scoring.

---

## 1. Business Problem & Objectives

An online multi-category retailer generated **\$2.23M in net revenue** across 2024–2025, yet faces two silent profitability leaks:
1. **Early post-purchase drop-off:** Average Month-1 cohort retention sits at **23.19%**, leaving growth dependent on continuous acquisition.
2. **Margin & return pressure:** High-volume categories like Electronics carry lower gross margins (**31.35%**), while Fashion & Apparel exhibits the highest return rate (**7.89%**).

**Goal:** Build an automated analytics pipeline and Star Schema data model to diagnose revenue/margin drivers, quantify retention decay, and identify **high-value churn-risk customers** for targeted win-back campaigns.

---

## 2. Project Architecture

```text
data/raw/ (Messy CSVs)
   │
   ▼  [src/etl_pipeline.py]
   ├──► reports/data_quality_report.md   (Audit: duplicates, nulls, orphans quarantined)
   ├──► data/processed/ecommerce.db      (SQLite: normalized + Star Schema tables)
   └──► data/star_schema/                (CSV + XLSX Star Schema for Power BI / Tableau)
           │
           ├──► [sql/analytics_queries.sql]   (CTEs, Window Functions, Cohort & RFM SQL)
           └──► [src/analysis_and_churn.py]   (EDA charts, RFM + Random Forest Churn Model)
                   ├──► data/star_schema/customer_rfm_churn.csv
                   ├──► data/star_schema/cohort_retention_matrix.csv
                   └──► reports/figures/*.png
```

---

## 3. Data Quality & Remediation Summary

Raw transactional tables (`customers`, `products`, `orders`, `order_items`) contained realistic ingestion defects. `src/etl_pipeline.py` audited and remediated them before loading `ecommerce.db` (see [Data Quality Report](reports/data_quality_report.md)):

| Table | Raw Rows | Clean Rows | Duplicates Removed | Quarantined Rows | Key Fixes Applied |
|---|---:|---:|---:|---:|---|
| `customers` | 2,535 | 2,500 | 35 | 0 | Standardized 45 region strings; imputed 20 null regions & 38 null emails |
| `products` | 60 | 60 | 0 | 0 | Standardized 8 category casing/whitespace issues; computed unit margins |
| `orders` | 10,141 | 10,009 | 120 | 12 | Normalized 90 slash dates; imputed 65 null shipping costs; quarantined 12 orphan orders |
| `order_items` | 18,499 | 18,289 | 150 | 60 | Imputed 110 null discounts; quarantined 35 non-positive qty & 25 zero-price rows |

---

## 4. Key Analytical Findings

### Executive KPIs (2024–2025)
- **Net Revenue:** \$2,225,638.14 across **8,808 completed orders** (9,997 total orders)
- **Gross Profit:** \$939,159.58 (**42.20% Gross Margin**)
- **Average Order Value (AOV):** \$252.68
- **Order Return Rate:** 7.23% | **Cancellation Rate:** 4.66%
- **Peak Month:** December 2025 (**\$245,683.77** net revenue, 997 completed orders)

### Revenue, Category Margin & Cohort Retention
- **Revenue vs. Profit Mix:** *Electronics* leads top-line revenue (\$802,370.79, 31.35% margin), whereas *Sports & Outdoors* delivers the highest total gross profit (\$257,977.16 at 44.09% margin) and *Health & Beauty* achieves the highest margin rate (**60.21%**).
- **Channel Quality:** *Email & Referral* produces the highest repeat-buyer rate (**83.50%**) and average customer LTV (**\$953.96**).
- **RFM Concentration:** **797 Champions** (32.9% of active buyers) generate **58.90%** of total revenue, while **525 At-Risk customers** represent **\$330,786.42** in historical spend.

![Monthly Revenue and Gross Profit](reports/figures/01_monthly_revenue_profit.png)
![Cohort Retention Heatmap](reports/figures/03_cohort_retention_heatmap.png)

### Leakage-Free Churn Modeling
- **Methodology:** Built a strictly leakage-free Random Forest classifier at cutoff `2025-09-30` to predict Q4 2025 churn (`2025-10-01` to `2025-12-31`), achieving **0.7853 ROC-AUC** on a 25% stratified holdout set.
- **Top Churn Drivers:** `recency_days`, `avg_gap_days`, and `completed_orders`.
- **Actionable Exposure:** **908 High-Risk customers** scored as of `2025-12-31` represent **\$361,461.02** in historical revenue exposure.

![Churn Risk Drivers](reports/figures/05_churn_risk_drivers.png)

---

## 5. Quantified Business Recommendations

1. **Launch a Targeted High-Risk Win-Back Campaign (\$36.1K+ Impact):** Deploy personalized 10%–15% margin-safe incentives to the **908 High-Risk customers** (prioritizing top-monetary At-Risk accounts exported in `data/star_schema/customer_rfm_churn.csv`). Recovering just **10%** of this exposed revenue adds **~\$36,146** in incremental sales.
2. **Shift Acquisition Budget Toward Email & Referral + High-Margin Bundles:** Reallocate paid spend toward referral loops (highest LTV at **\$953.96**) and bundle *Electronics* purchases with high-margin *Health & Beauty* or *Sports & Outdoors* accessories to lift blended gross margin above 44%.
3. **Audit Fashion & Apparel Sizing/Quality:** Reducing *Fashion & Apparel*'s **7.89%** return rate by 1.5 percentage points through improved sizing guidance directly recovers gross margin and lowers reverse-logistics costs.
4. **Automate a 30-Day Post-Purchase Onboarding Flow:** Address the Month-1 retention drop (**23.19%** average retention) with a Day-14 replenishment/cross-sell trigger before customers exceed their `avg_gap_days` threshold.

---

## 6. Tech Stack & Repository Structure

- **Languages & Libraries:** Python (`pandas`, `numpy`, `scikit-learn`, `matplotlib`, `seaborn`, `Faker`, `openpyxl`), SQL (SQLite with CTEs & Window Functions)
- **BI Modeling:** Power BI / Tableau Star Schema (`dim_customers`, `dim_products`, `dim_date`, `fact_sales`, `customer_rfm_churn`) + DAX Measures

```text
├── run_pipeline.py                    # One-command full pipeline runner
├── requirements.txt
├── src/
│   ├── generate_data.py               # Realistic multi-table messy dataset generator
│   ├── etl_pipeline.py                # Cleaning, quality audit, SQLite & Star Schema export
│   ├── run_sql_checks.py              # Automated runner for SQL analytics queries
│   └── analysis_and_churn.py          # EDA plots, RFM, cohorts & Random Forest churn model
├── sql/
│   └── analytics_queries.sql          # 7 portfolio-grade SQL queries (CTEs, LAG, NTILE, cohorts)
├── notebooks/
│   └── eda_retention_churn.ipynb      # Interactive analytical walkthrough notebook
├── dashboards/
│   └── bi_modeling_guide.md           # Star Schema relationships, DAX measures & dashboard layout
└── reports/
    ├── data_quality_report.md         # Automated raw-vs-clean data audit
    ├── insights_summary.json          # Verified KPI & model metrics output
    └── figures/                       # Publication-ready PNG charts
```

---

## 7. How to Reproduce

```bash
pip install -r requirements.txt
python run_pipeline.py
```

Or open `notebooks/eda_retention_churn.ipynb` to explore the tables and visualizations interactively, and import `data/star_schema/ecommerce_star_schema.xlsx` into Power BI using [dashboards/bi_modeling_guide.md](dashboards/bi_modeling_guide.md).

