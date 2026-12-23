# Next-quarter inactivity and pilot design

[Back to the dashboard gallery](../README.md) ? [Backtest results](../reports/backtest.csv) ? [Proposed groups](../reports/pilot.csv)

The project contains two evaluations. The random forest in the exploration script uses a stratified customer split within a single quarter. Its scores appear in customer_rfm_churn.csv and the static EDA figures. Power BI uses the expanding-window model in next_quarter_scores.csv. Use its out-of-time results when discussing the pilot.

## Model selection

At each quarter end, predict no completed order in the following calendar quarter among all prior buyers. A gradient-boosted tree model uses days since first and last purchase, cumulative orders, revenue, profit and order counts over 30, 90 and 180 days. Training expands from June 2024 using only snapshots whose outcomes have matured. Buyers may recur across quarters, as they would in a recurring campaign.

| Test quarter | Buyers | Recency AUC | Model AUC | Top fifth lift |
|---|---:|---:|---:|---:|
| 2025 Q2 | 1,482 | .568 | .556 | 1.15x |
| 2025 Q3 | 1,937 | .584 | .623 | 1.22x |
| 2025 Q4 | 2,243 | .728 | .725 | 1.39x |

AUC measures ranking quality. Lift divides inactivity in the highest-scoring fifth by overall inactivity. See reports/backtest.csv for Brier error (lower is better). Recency won two quarters. Keep it as the default ranking until more periods demonstrate consistent improvement. Treat Q1 2026 scores in data/star_schema/next_quarter_scores.csv as experimental. No Q1 outcomes are available.

## Pilot design

reports/pilot.csv selects 200 buyers scoring at least 0.65, ranked by score times positive historical gross profit. This heuristic prioritizes valuable inactive buyers. It cannot estimate response to an offer. The threshold and capacity are illustrative. The `last` and `first` columns in the scores file measure days since those purchases.

A fixed seed assigns 100 buyers per arm. Compare the share purchasing in Q1 across all assigned buyers and report uncertainty. Check incremental profit after incentives and contact costs. At $5 cost per treated buyer and $50 contribution per incremental buyer, break-even requires a 10 percentage point increase. A five-point increase would lose $250. Edit the blue inputs to test other assumptions. Use a power calculation before a real rollout. No outreach occurred.
