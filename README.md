# E-commerce sales, retention and churn

**Which products generate the most profit, and which customers are worth targeting for a return visit?** This portfolio project follows 2,426 buyers across two years of synthetic retail transactions. It connects order-level analysis in SQLite with customer segmentation, quarterly churn testing and a five-page Power BI report.

[Power BI report](dashboards/Commerce.pbix) · [Excel dashboard](reports/Commerce.xlsx) · [Architecture](docs/architecture.md) · [SQL queries](sql/analytics_queries.sql) · [DAX measures](dashboards/Measures.dax) · [Run locally](#run-locally)

![Executive overview showing revenue, gross profit, margin, orders and regional performance](docs/screenshots/01-overview.png)

## What the data shows

January 2024 through December 2025 · USD · [KPI source](reports/insights_summary.json)

| Net revenue | Gross profit | Gross margin | Completed orders | Average order | Repeat buyer rate |
|---:|---:|---:|---:|---:|---:|
| $2,225,638 | $939,160 | 42.2% | 8,808 | $252.68 | 82.23% |

- **Revenue and profit have different leaders.** Electronics led sales at $802,371. Sports & Outdoors earned $257,977 in gross profit, about $6,404 more than Electronics on roughly $217,000 less revenue. Compare incremental profit when allocating promotions. [Category calculations](sql/portfolio_checks.sql)
- **Return rates vary by category.** Fashion & Apparel had the highest share of returned orders at 7.81%, compared with 6.48% for Sports & Outdoors. Collect return reasons by product before changing policy. The data cannot explain why customers returned items.
- **Repeat purchasing depends on the observation window.** Of 2,426 buyers, 1,995 bought again during the study. The average month-one retention rate was 24.2% across 23 eligible cohorts. Test a first-month follow-up and measure incremental orders against a control group. [Cohort data](data/star_schema/cohort_retention_matrix.csv)
- **Start with recency for targeting.** Days since last purchase ranked buyers by inactivity risk more accurately than the boosted model in two of three quarters. In Q4 its highest-risk fifth had 77.9% inactivity versus 56.0% overall. That concentration helps prioritize a test, but it cannot predict who will respond to an offer. [Backtest](reports/backtest.csv)

## Explore the Power BI report

Download [Commerce.pbix](dashboards/Commerce.pbix) and open it in Power BI Desktop. The report contains **32 DAX measures, 18 page-level slicers and 20 KPI cards**. Start on the executive overview above. Select a year or region to narrow the totals, then select a chart bar to explore related visuals. Click any screenshot to open it at full size.

### 02 · Product economics

Compare gross margin and order returns, then select a category to inspect its products. A multi-category order can appear under several categories. The total counts each order once.

![Product economics with category margin and return comparisons and a product detail table](docs/screenshots/02-products.png)

### 03 · Customer behavior

Filter by channel, region or loyalty tier to compare active buyers, repeat purchasing and profit per buyer. Repeat purchase counts reflect the selected period.

![Customer behavior showing active buyers by month, channel repeat rates and regional performance](docs/screenshots/03-customers.png)

### 04 · Cohort retention

Choose an entry year or first purchase month. Month 1 means the next calendar month. The total averages eligible cohorts equally. Blank cells indicate months beyond the observation window.

![Cohort retention with month one, three and six rates and monthly retention table](docs/screenshots/04-retention.png)

### 05 · Churn and retention pilot

Select a risk band or pilot arm to inspect buyers. The model flags 1,084 buyers at the illustrative 65% threshold. The proposed pilot uses 200 of them, randomly split between offer and control. No campaign ran and no Q1 2026 outcomes are available.

![Churn report showing RFM segments, gross profit by risk band and the proposed pilot](docs/screenshots/05-churn.png)

## Project architecture

```mermaid
flowchart TD
    A["Four raw CSVs"] --> B["Python ETL"]
    B --> C["SQLite"]
    B --> D["Star schema"]
    B --> E["Audit and quarantine"]
    C --> F["SQL analysis"]
    D --> G["RFM and cohorts"]
    G --> H["Quarterly churn tests"]
    C --> H
    H --> I["Excel and pilot CSV"]
    H --> J["Power BI template"]
    D --> J
    G --> J
    J --> K["Power BI Desktop"]
```

[Data model and metric definitions](docs/architecture.md) · [Model evaluation and pilot economics](docs/model.md) · [Quality audit](reports/data_quality_report.md)

## Run locally

Use Python 3.12 or newer from the repository root. The supplied synthetic CSVs are sufficient. Power BI Desktop is only needed to edit or save the interactive report.

```bash
python -m venv .venv
# Activate with .venv\Scripts\Activate.ps1 in PowerShell
# On macOS or Linux use source .venv/bin/activate
python -m pip install -r requirements.txt
python run_pipeline.py
python verify.py
python check_docs.py
```

Close the Excel workbook before rebuilding. The default run preserves the raw files. The optional `--regenerate` flag replaces them. The [verification script](verify.py) checks the supplied snapshot. New periods require updated cutoff dates and test expectations.

| To inspect | Open or run |
|---|---|
| Cleaning and key checks | [ETL pipeline](src/etl_pipeline.py) |
| SQL windows, rankings and cohorts | `python src/run_sql_checks.py` |
| Exploratory analysis | [Notebook](notebooks/eda_retention_churn.ipynb) in Jupyter after the pipeline |
| Temporal validation and pilot scoring | [Advanced analysis](src/advanced.py) |
| Rebuild the Power BI template | `python dashboards/build_report.py` |
| Continuous integration | [GitHub Actions workflow](.github/workflows/check.yml) |

**Power BI refresh.** The PBIX and [template](dashboards/Commerce.pbit) embed the project snapshot. Desktop Refresh reloads those rows. To include changed CSVs, rebuild the template, open it in Desktop and save a new PBIX. Keep a copy of any manual report edits.

## Scope and license

All customers and transactions are simulated. The results illustrate analytical methods and have no measured commercial impact. The project code is distributed under the [MIT License](LICENSE).
