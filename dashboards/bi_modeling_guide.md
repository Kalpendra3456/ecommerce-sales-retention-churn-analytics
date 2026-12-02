# Power BI & Tableau Star Schema Modeling Guide

This guide explains how to connect the exported Star Schema in `data/star_schema/ecommerce_star_schema.xlsx` (or the individual CSVs + `customer_rfm_churn.csv`) into **Power BI Desktop** or **Tableau**.

---

## 1. Star Schema Data Model

### Tables to Import
- **`fact_sales`** *(Fact table — line-item granularity)*
- **`dim_customers`** *(Dimension — customer demographics & acquisition channel)*
- **`dim_products`** *(Dimension — SKU catalog, category, list price & unit cost)*
- **`dim_date`** *(Calendar dimension — 2024-01-01 to 2025-12-31)*
- **`customer_rfm_churn`** *(Analytical bridge/dimension — RFM segment & ML churn risk tier)*
- **`cohort_retention_matrix`** *(Disconnected summary table for retention heatmap)*

### Relationships (Cardinality & Cross-Filter Direction)
| From Table | Column | To Table | Column | Cardinality | Filter Direction |
|---|---|---|---|---|---|
| `dim_customers` | `customer_id` | `fact_sales` | `customer_id` | 1 : * | Single (`dim_customers` -> `fact_sales`) |
| `dim_products` | `product_id` | `fact_sales` | `product_id` | 1 : * | Single (`dim_products` -> `fact_sales`) |
| `dim_date` | `date_key` | `fact_sales` | `date_key` | 1 : * | Single (`dim_date` -> `fact_sales`) |
| `dim_customers` | `customer_id` | `customer_rfm_churn` | `customer_id` | 1 : 1 | Both (or Single `customer_rfm_churn` -> `dim_customers`) |

> **Tip:** In Power BI, mark `dim_date` as the **Date Table** using `full_date` (or sort `year_month` by `date_key` / `year` & `month_num`).

---

## 2. Ready-to-Paste Power BI DAX Measures

Create a dedicated `_Measures` table in Power BI and paste these measures:

```dax
Net Revenue =
SUM(fact_sales[net_revenue])

Gross Profit =
SUM(fact_sales[gross_profit])

Gross Margin % =
DIVIDE([Gross Profit], [Net Revenue], 0)

Completed Orders =
CALCULATE(
    DISTINCTCOUNT(fact_sales[order_id]),
    fact_sales[is_completed] = 1
)

Average Order Value (AOV) =
DIVIDE([Net Revenue], [Completed Orders], 0)

Total Line Items =
COUNTROWS(fact_sales)

Item Return Rate % =
DIVIDE(SUM(fact_sales[is_returned]), [Total Line Items], 0)

MoM Revenue Growth % =
VAR CurrentRev = [Net Revenue]
VAR PrevMonthRev =
    CALCULATE(
        [Net Revenue],
        DATEADD(dim_date[full_date], -1, MONTH)
    )
RETURN
DIVIDE(CurrentRev - PrevMonthRev, PrevMonthRev, BLANK())

Repeat Customers =
CALCULATE(
    DISTINCTCOUNT(customer_rfm_churn[customer_id]),
    customer_rfm_churn[frequency] >= 2
)

Repeat Buyer Rate % =
DIVIDE(
    [Repeat Customers],
    DISTINCTCOUNT(customer_rfm_churn[customer_id]),
    0
)

High-Risk Revenue Exposure =
CALCULATE(
    SUM(customer_rfm_churn[monetary]),
    customer_rfm_churn[churn_risk_tier] = "High Risk"
)
```

---

## 3. Tableau Calculated Field Equivalents

- **Gross Margin %**: `SUM([gross_profit]) / SUM([net_revenue])`
- **AOV**: `SUM([net_revenue]) / COUNTD(IF [is_completed] = 1 THEN [order_id] END)`
- **Item Return Rate %**: `SUM([is_returned]) / COUNT([order_item_id])`
- **MoM Revenue Growth %**: `(ZN(SUM([net_revenue])) - LOOKUP(ZN(SUM([net_revenue])), -1)) / ABS(LOOKUP(ZN(SUM([net_revenue])), -1))`
- **High-Risk Customer Flag**: `IF [churn_risk_tier] = "High Risk" THEN 1 ELSE 0 END`

---

## 4. Recommended 3-Page Dashboard Layout

1. **Page 1 — Executive Sales & Margin Overview**
   - **KPI Cards:** Net Revenue, Gross Profit, Gross Margin %, Completed Orders, AOV
   - **Line + Bar Combo:** Monthly Net Revenue & Gross Profit (`dim_date[year_month]`)
   - **Horizontal Bar:** Revenue vs. Gross Margin % by Product Category
   - **Slicers:** `Year`, `Region`, `Acquisition Channel`
2. **Page 2 — Retention, Cohorts & Return Diagnostics**
   - **Matrix Heatmap:** `cohort_retention_matrix` (Month 0 to Month 8 conditional formatting)
   - **Scatter / Quadrant:** Product Category Margin % vs. Return Rate %
   - **Table:** Top 10 Products by Profit & Bottom 5 by Return Rate
3. **Page 3 — RFM Segmentation & Churn Win-Back Console**
   - **Donut / Bar:** Customer Count & Revenue Share by `rfm_segment`
   - **KPI Callout:** High-Risk Customers & Historical Revenue Exposure
   - **Actionable Table:** Filter `churn_risk_tier = "High Risk"` sorted by `monetary` descending (ready for CRM export)

