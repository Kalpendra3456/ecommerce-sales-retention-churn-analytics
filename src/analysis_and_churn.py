"""Exploratory analysis, RFM segmentation, Cohort Retention, and Leakage-Free Churn Modeling.

Reads from data/processed/ecommerce.db, generates:
- reports/figures/01_monthly_revenue_profit.png
- reports/figures/02_category_margin_returns.png
- reports/figures/03_cohort_retention_heatmap.png
- reports/figures/04_rfm_segmentation.png
- reports/figures/05_churn_risk_drivers.png
- data/star_schema/customer_rfm_churn.csv
- data/star_schema/cohort_retention_matrix.csv
- reports/insights_summary.json
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "data" / "processed" / "ecommerce.db"
STAR_DIR = PROJECT_ROOT / "data" / "star_schema"
FIG_DIR = PROJECT_ROOT / "reports" / "figures"
REPORTS_DIR = PROJECT_ROOT / "reports"

sns.set_theme(style="whitegrid", context="notebook")
PALETTE = ["#1B365D", "#2E86AB", "#F18F01", "#C73E1D", "#3B7A57", "#6C757D"]


def load_star_tables() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    with sqlite3.connect(DB_PATH) as conn:
        fact = pd.read_sql_query("SELECT * FROM fact_sales", conn)
        dim_cust = pd.read_sql_query("SELECT * FROM dim_customers", conn)
        dim_prod = pd.read_sql_query("SELECT * FROM dim_products", conn)
        dim_date = pd.read_sql_query("SELECT * FROM dim_date", conn)
    fact["order_date_dt"] = pd.to_datetime(fact["order_date"])
    dim_cust["signup_date_dt"] = pd.to_datetime(dim_cust["signup_date"])
    return fact, dim_cust, dim_prod, dim_date


def plot_monthly_revenue_profit(fact: pd.DataFrame, dim_date: pd.DataFrame) -> pd.DataFrame:
    monthly = (
        fact.merge(dim_date[["date_key", "year_month"]], on="date_key", how="left")
        .groupby("year_month", as_index=False)
        .agg(
            net_revenue=("net_revenue", "sum"),
            gross_profit=("gross_profit", "sum"),
            orders=("order_id", lambda s: s[fact.loc[s.index, "is_completed"] == 1].nunique()),
        )
        .sort_values("year_month")
    )
    monthly["mom_growth_pct"] = monthly["net_revenue"].pct_change() * 100

    fig, ax = plt.subplots(figsize=(12, 5.5))
    x = np.arange(len(monthly))
    ax.bar(x, monthly["net_revenue"], color="#2E86AB", alpha=0.85, label="Net Revenue ($)")
    ax.plot(x, monthly["gross_profit"], color="#F18F01", marker="o", linewidth=2.5, label="Gross Profit ($)")

    ax.set_title("Monthly Net Revenue vs. Gross Profit (2024 - 2025)", fontsize=14, fontweight="bold", pad=14)
    ax.set_ylabel("USD ($)", fontsize=11)
    ax.set_xticks(x)
    ax.set_xticklabels(monthly["year_month"], rotation=45, ha="right", fontsize=9)
    ax.set_ylim(0, monthly["net_revenue"].max() * 1.15)
    ax.yaxis.set_major_formatter(mticker.StrMethodFormatter("${x:,.0f}"))
    ax.legend(frameon=True, loc="upper left")

    # Annotate peak month
    peak_idx = int(monthly["net_revenue"].idxmax())
    peak_row = monthly.loc[peak_idx]
    ax.annotate(
        f"Peak: ${peak_row['net_revenue']:,.0f}",
        xy=(peak_idx, peak_row["net_revenue"]),
        xytext=(peak_idx - 3, peak_row["net_revenue"] * 1.07),
        arrowprops={"arrowstyle": "->", "color": "#1B365D"},
        fontsize=9.5,
        fontweight="bold",
        color="#1B365D",
    )

    plt.tight_layout()
    fig.savefig(FIG_DIR / "01_monthly_revenue_profit.png", dpi=200)
    plt.close(fig)
    return monthly


def plot_category_performance(fact: pd.DataFrame, dim_prod: pd.DataFrame) -> pd.DataFrame:
    cat_df = (
        fact.merge(dim_prod[["product_id", "category"]], on="product_id", how="left")
        .groupby("category", as_index=False)
        .agg(
            net_revenue=("net_revenue", "sum"),
            gross_profit=("gross_profit", "sum"),
            total_items=("order_item_id", "count"),
            returned_items=("is_returned", "sum"),
        )
        .sort_values("net_revenue", ascending=True)
    )
    cat_df["gross_margin_pct"] = (cat_df["gross_profit"] / cat_df["net_revenue"]) * 100
    cat_df["return_rate_pct"] = (cat_df["returned_items"] / cat_df["total_items"]) * 100

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))

    axes[0].barh(cat_df["category"], cat_df["net_revenue"], color="#1B365D", alpha=0.9, label="Net Revenue")
    axes[0].barh(cat_df["category"], cat_df["gross_profit"], color="#3B7A57", alpha=0.9, label="Gross Profit")
    axes[0].set_title("Revenue & Gross Profit by Category", fontsize=12.5, fontweight="bold")
    axes[0].xaxis.set_major_formatter(mticker.FuncFormatter(lambda val, pos: f"${val / 1000:,.0f}k"))
    axes[0].legend(loc="lower right")

    x = np.arange(len(cat_df))
    width = 0.36
    axes[1].bar(x - width / 2, cat_df["gross_margin_pct"], width, color="#2E86AB", label="Gross Margin %")
    axes[1].bar(x + width / 2, cat_df["return_rate_pct"], width, color="#C73E1D", label="Return Rate %")
    axes[1].set_title("Gross Margin % vs. Item Return Rate %", fontsize=12.5, fontweight="bold")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(cat_df["category"], rotation=25, ha="right", fontsize=9)
    axes[1].set_ylabel("Percentage (%)")
    axes[1].legend()

    plt.tight_layout()
    fig.savefig(FIG_DIR / "02_category_margin_returns.png", dpi=200)
    plt.close(fig)
    return cat_df


def build_cohort_retention(fact: pd.DataFrame) -> pd.DataFrame:
    completed = fact[fact["is_completed"] == 1].copy()
    completed["order_month"] = completed["order_date_dt"].dt.to_period("M")

    first_order = completed.groupby("customer_id")["order_month"].min().rename("cohort_month")
    completed = completed.merge(first_order, on="customer_id", how="left")
    completed["cohort_index"] = (completed["order_month"] - completed["cohort_month"]).apply(lambda x: x.n)

    cohort_counts = (
        completed.groupby(["cohort_month", "cohort_index"])["customer_id"]
        .nunique()
        .unstack(fill_value=0)
    )
    for age in cohort_counts.columns:
        cohort_counts.loc[cohort_counts.index + age > completed.order_month.max(), age] = np.nan
    cohort_sizes = cohort_counts[0]
    retention = cohort_counts.divide(cohort_sizes, axis=0) * 100

    # Keep clean 2024 cohorts up to 9 months for crisp executive heatmap
    retention_plot = retention.loc[retention.index <= pd.Period("2025-03", freq="M")].iloc[:, :9].copy()
    retention_plot.index = retention_plot.index.astype(str)

    fig, ax = plt.subplots(figsize=(11.5, 6.5))
    sns.heatmap(
        retention_plot,
        annot=True,
        fmt=".1f",
        cmap="YlGnBu",
        vmin=0,
        vmax=65,
        linewidths=0.4,
        cbar_kws={"label": "Retention Rate (%)"},
        ax=ax,
    )
    ax.set_title("Monthly Customer Cohort Retention (%) — Months 0 to 8", fontsize=14, fontweight="bold", pad=12)
    ax.set_xlabel("Months Since First Purchase", fontsize=11)
    ax.set_ylabel("Acquisition Cohort Month", fontsize=11)
    plt.tight_layout()
    fig.savefig(FIG_DIR / "03_cohort_retention_heatmap.png", dpi=200)
    plt.close(fig)

    export_matrix = retention.copy()
    export_matrix.index = export_matrix.index.astype(str)
    export_matrix.insert(0, "cohort_size", cohort_sizes.values)
    export_matrix.round(2).to_csv(STAR_DIR / "cohort_retention_matrix.csv")
    return retention


def compute_rfm(fact: pd.DataFrame, snapshot_date: pd.Timestamp) -> pd.DataFrame:
    completed = fact[fact["is_completed"] == 1].copy()
    rfm = completed.groupby("customer_id", as_index=False).agg(
        last_purchase=("order_date_dt", "max"),
        frequency=("order_id", "nunique"),
        monetary=("net_revenue", "sum"),
    )
    rfm["recency_days"] = (snapshot_date - rfm["last_purchase"]).dt.days
    rfm["monetary"] = rfm["monetary"].round(2)

    rfm["r_score"] = pd.qcut(rfm["recency_days"].rank(method="first"), 4, labels=[4, 3, 2, 1]).astype(int)
    rfm["f_score"] = pd.qcut(rfm["frequency"].rank(method="first"), 4, labels=[1, 2, 3, 4]).astype(int)
    rfm["m_score"] = pd.qcut(rfm["monetary"].rank(method="first"), 4, labels=[1, 2, 3, 4]).astype(int)

    def assign_segment(row: pd.Series) -> str:
        r, f, m = row["r_score"], row["f_score"], row["m_score"]
        if r >= 3 and f >= 3 and m >= 3:
            return "Champions"
        if f >= 3 and r >= 2:
            return "Loyal Customers"
        if r <= 2 and (f >= 2 or m >= 3):
            return "At Risk"
        if r == 1 and f == 1:
            return "Hibernating"
        return "Potential / Regular"

    rfm["rfm_segment"] = rfm.apply(assign_segment, axis=1)
    return rfm


def build_customer_features(
    fact: pd.DataFrame,
    dim_cust: pd.DataFrame,
    dim_prod: pd.DataFrame,
    as_of_date: pd.Timestamp,
) -> pd.DataFrame:
    """Compute strictly leakage-free behavioral features up to `as_of_date`."""
    hist = fact[fact["order_date_dt"] <= as_of_date].merge(
        dim_prod[["product_id", "category"]], on="product_id", how="left"
    )
    completed = hist[hist["is_completed"] == 1]

    order_level = hist.groupby(["customer_id", "order_id"], as_index=False).agg(
        order_date=("order_date_dt", "max"),
        is_completed=("is_completed", "max"),
        is_returned=("is_returned", "max"),
        net_revenue=("net_revenue", "sum"),
        discount_pct=("discount_pct", "mean"),
    )

    comp_orders = order_level[order_level["is_completed"] == 1].sort_values(["customer_id", "order_date"])

    # Average inter-purchase gap
    comp_orders["prev_date"] = comp_orders.groupby("customer_id")["order_date"].shift(1)
    comp_orders["gap_days"] = (comp_orders["order_date"] - comp_orders["prev_date"]).dt.days

    agg_comp = comp_orders.groupby("customer_id", as_index=False).agg(
        recency_days=("order_date", lambda s: int((as_of_date - s.max()).days)),
        completed_orders=("order_id", "nunique"),
        total_spend=("net_revenue", "sum"),
        avg_order_value=("net_revenue", "mean"),
        avg_discount_pct=("discount_pct", "mean"),
        avg_gap_days=("gap_days", "mean"),
    )

    agg_all = order_level.groupby("customer_id", as_index=False).agg(
        total_orders=("order_id", "nunique"),
        returned_orders=("is_returned", "sum"),
    )
    cat_breadth = completed.groupby("customer_id", as_index=False)["category"].nunique().rename(
        columns={"category": "category_breadth"}
    )

    feats = (
        dim_cust[dim_cust["signup_date_dt"] <= as_of_date][
            ["customer_id", "region", "acquisition_channel", "loyalty_tier", "signup_date_dt"]
        ]
        .merge(agg_comp, on="customer_id", how="inner")
        .merge(agg_all, on="customer_id", how="left")
        .merge(cat_breadth, on="customer_id", how="left")
    )

    feats["tenure_days"] = (as_of_date - feats["signup_date_dt"]).dt.days.clip(lower=1)
    feats["return_rate"] = (feats["returned_orders"] / feats["total_orders"]).fillna(0.0)
    feats["avg_gap_days"] = feats["avg_gap_days"].fillna(feats["tenure_days"])
    feats["category_breadth"] = feats["category_breadth"].fillna(1)
    return feats


def train_and_score_churn(
    fact: pd.DataFrame,
    dim_cust: pd.DataFrame,
    dim_prod: pd.DataFrame,
) -> tuple[pd.DataFrame, dict]:
    """Train leakage-free Q4 2025 churn model on T_cutoff=2025-09-30 and score as of 2025-12-31."""
    cutoff_dt = pd.Timestamp("2025-09-30")
    end_dt = pd.Timestamp("2025-12-31")

    # Features up to 2025-09-30
    train_feats = build_customer_features(fact, dim_cust, dim_prod, cutoff_dt)

    # Target: 1 if customer made 0 completed purchases in Q4 2025 (2025-10-01 to 2025-12-31)
    q4_buyers = set(
        fact[(fact["order_date_dt"] > cutoff_dt) & (fact["order_date_dt"] <= end_dt) & (fact["is_completed"] == 1)][
            "customer_id"
        ].unique()
    )
    train_feats["churned_q4"] = (~train_feats["customer_id"].isin(q4_buyers)).astype(int)

    num_cols = [
        "recency_days",
        "completed_orders",
        "total_spend",
        "avg_order_value",
        "avg_discount_pct",
        "avg_gap_days",
        "tenure_days",
        "return_rate",
        "category_breadth",
    ]
    cat_cols = ["region", "acquisition_channel"]

    X = train_feats[num_cols + cat_cols]
    y = train_feats["churned_q4"]

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)

    pre = ColumnTransformer(
        transformers=[
            ("num", "passthrough", num_cols),
            ("cat", OneHotEncoder(handle_unknown="ignore"), cat_cols),
        ]
    )
    clf = Pipeline(
        steps=[
            ("pre", pre),
            ("rf", RandomForestClassifier(n_estimators=250, max_depth=8, min_samples_leaf=8, random_state=42)),
        ]
    )
    clf.fit(X_train, y_train)
    y_prob = clf.predict_proba(X_test)[:, 1]
    y_pred = (y_prob >= 0.5).astype(int)
    roc_auc = float(roc_auc_score(y_test, y_prob))
    cls_rep = classification_report(y_test, y_pred, output_dict=True)

    # Extract top feature importances
    ohe_names = list(clf.named_steps["pre"].named_transformers_["cat"].get_feature_names_out(cat_cols))
    all_feat_names = num_cols + ohe_names
    importances = pd.DataFrame(
        {"feature": all_feat_names, "importance": clf.named_steps["rf"].feature_importances_}
    ).sort_values("importance", ascending=False)

    # Fit on full cutoff dataset and score end-of-year snapshot (2025-12-31) for 2026 retention action
    clf.fit(X, y)
    live_feats = build_customer_features(fact, dim_cust, dim_prod, end_dt)
    live_feats["churn_probability"] = np.round(clf.predict_proba(live_feats[num_cols + cat_cols])[:, 1], 4)
    live_feats["churn_risk_tier"] = pd.cut(
        live_feats["churn_probability"],
        bins=[-0.01, 0.45, 0.70, 1.01],
        labels=["Low Risk", "Medium Risk", "High Risk"],
    ).astype(str)

    # Plot RFM and Churn Risk Drivers
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    top_imp = importances.head(10).sort_values("importance", ascending=True)
    axes[0].barh(top_imp["feature"], top_imp["importance"], color="#1B365D")
    axes[0].set_title(f"Top Churn Drivers (Random Forest, ROC-AUC = {roc_auc:.3f})", fontsize=12, fontweight="bold")
    axes[0].set_xlabel("Feature Importance")

    risk_summary = (
        live_feats.groupby("churn_risk_tier", as_index=False)
        .agg(customers=("customer_id", "count"), historical_revenue=("total_spend", "sum"))
    )
    tier_order = ["Low Risk", "Medium Risk", "High Risk"]
    risk_summary["churn_risk_tier"] = pd.Categorical(risk_summary["churn_risk_tier"], categories=tier_order, ordered=True)
    risk_summary = risk_summary.sort_values("churn_risk_tier")

    colors = ["#3B7A57", "#F18F01", "#C73E1D"]
    axes[1].bar(risk_summary["churn_risk_tier"], risk_summary["historical_revenue"], color=colors)
    axes[1].set_title("Historical Revenue Exposure by Churn Risk Tier", fontsize=12, fontweight="bold")
    axes[1].yaxis.set_major_formatter(mticker.StrMethodFormatter("${x:,.0f}"))
    for idx, row in enumerate(risk_summary.itertuples()):
        axes[1].text(
            idx,
            row.historical_revenue * 1.015,
            f"{row.customers:,} custs",
            ha="center",
            fontsize=9.5,
            fontweight="bold",
        )

    plt.tight_layout()
    fig.savefig(FIG_DIR / "05_churn_risk_drivers.png", dpi=200)
    plt.close(fig)

    metrics = {
        "cutoff_date": "2025-09-30",
        "eval_window": "2025-10-01 to 2025-12-31",
        "train_eval_customers": int(len(train_feats)),
        "q4_churn_rate_pct": round(float(y.mean() * 100), 2),
        "test_roc_auc": round(roc_auc, 4),
        "test_accuracy": round(float(cls_rep["accuracy"]), 4),
        "top_3_features": top_imp.tail(3)["feature"].tolist()[::-1],
    }
    return live_feats[["customer_id", "churn_probability", "churn_risk_tier", "return_rate", "category_breadth"]], metrics


def plot_rfm_segments(rfm_full: pd.DataFrame) -> pd.DataFrame:
    seg_df = (
        rfm_full.groupby("rfm_segment", as_index=False)
        .agg(
            customers=("customer_id", "count"),
            total_revenue=("monetary", "sum"),
            avg_recency=("recency_days", "mean"),
            avg_frequency=("frequency", "mean"),
            avg_monetary=("monetary", "mean"),
            avg_churn_prob=("churn_probability", "mean"),
        )
        .sort_values("total_revenue", ascending=False)
    )
    seg_df["revenue_share_pct"] = (seg_df["total_revenue"] / seg_df["total_revenue"].sum()) * 100
    seg_df["customer_share_pct"] = (seg_df["customers"] / seg_df["customers"].sum()) * 100

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    axes[0].barh(seg_df["rfm_segment"][::-1], seg_df["customers"][::-1], color="#2E86AB")
    axes[0].set_title("Customer Count by RFM Segment", fontsize=12.5, fontweight="bold")
    axes[0].set_xlabel("Number of Customers")

    axes[1].barh(seg_df["rfm_segment"][::-1], seg_df["total_revenue"][::-1], color="#F18F01")
    axes[1].set_title("Total Net Revenue by RFM Segment", fontsize=12.5, fontweight="bold")
    axes[1].xaxis.set_major_formatter(mticker.FuncFormatter(lambda val, pos: f"${val / 1000:,.0f}k"))

    plt.tight_layout()
    fig.savefig(FIG_DIR / "04_rfm_segmentation.png", dpi=200)
    plt.close(fig)
    return seg_df


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    STAR_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    fact, dim_cust, dim_prod, dim_date = load_star_tables()
    snapshot_date = pd.Timestamp("2025-12-31")

    monthly_df = plot_monthly_revenue_profit(fact, dim_date)
    cat_df = plot_category_performance(fact, dim_prod)
    retention_df = build_cohort_retention(fact)
    rfm_df = compute_rfm(fact, snapshot_date)
    churn_df, churn_metrics = train_and_score_churn(fact, dim_cust, dim_prod)

    rfm_full = rfm_df.merge(
        dim_cust[["customer_id", "region", "acquisition_channel", "loyalty_tier"]],
        on="customer_id",
        how="left",
    ).merge(churn_df, on="customer_id", how="left")

    rfm_full["expected_at_risk_revenue"] = np.where(
        rfm_full["churn_risk_tier"] == "High Risk",
        (rfm_full["monetary"] * rfm_full["churn_probability"]).round(2),
        0.0,
    )
    rfm_full.to_csv(STAR_DIR / "customer_rfm_churn.csv", index=False)

    # Also save into SQLite for SQL querying
    with sqlite3.connect(DB_PATH) as conn:
        rfm_full.to_sql("customer_rfm_churn", conn, index=False, if_exists="replace")

    seg_summary = plot_rfm_segments(rfm_full)

    # Compile verified executive insights summary
    order_summary = fact.groupby("order_id", as_index=False).agg(
        order_status=("order_status", "max"),
        net_revenue=("net_revenue", "sum"),
        gross_profit=("gross_profit", "sum"),
    )
    completed_orders = order_summary[order_summary["order_status"] == "Completed"]
    total_rev = float(completed_orders["net_revenue"].sum())
    total_profit = float(completed_orders["gross_profit"].sum())

    at_risk_seg = seg_summary[seg_summary["rfm_segment"] == "At Risk"].iloc[0]
    champions_seg = seg_summary[seg_summary["rfm_segment"] == "Champions"].iloc[0]
    high_risk_custs = rfm_full[rfm_full["churn_risk_tier"] == "High Risk"]

    summary = {
        "kpis": {
            "total_orders": int(len(order_summary)),
            "completed_orders": int(len(completed_orders)),
            "buying_customers": int(rfm_full["customer_id"].nunique()),
            "total_net_revenue": round(total_rev, 2),
            "total_gross_profit": round(total_profit, 2),
            "gross_margin_pct": round((total_profit / total_rev) * 100, 2),
            "avg_order_value": round(total_rev / len(completed_orders), 2),
            "return_rate_pct": round(float((order_summary["order_status"] == "Returned").mean() * 100), 2),
            "cancel_rate_pct": round(float((order_summary["order_status"] == "Cancelled").mean() * 100), 2),
            "repeat_buyer_rate_pct": round(float((rfm_full["frequency"] >= 2).mean() * 100), 2),
        },
        "top_category": cat_df.sort_values("net_revenue", ascending=False).iloc[0].to_dict(),
        "highest_return_category": cat_df.sort_values("return_rate_pct", ascending=False).iloc[0].to_dict(),
        "monthly_peak": monthly_df.sort_values("net_revenue", ascending=False).iloc[0][
            ["year_month", "net_revenue", "gross_profit", "orders"]
        ].to_dict(),
        "rfm_highlights": {
            "champions_customers": int(champions_seg["customers"]),
            "champions_revenue_share_pct": round(float(champions_seg["revenue_share_pct"]), 2),
            "at_risk_customers": int(at_risk_seg["customers"]),
            "at_risk_revenue": round(float(at_risk_seg["total_revenue"]), 2),
        },
        "churn_model": churn_metrics,
        "high_risk_action_pool": {
            "high_risk_customers": int(len(high_risk_custs)),
            "historical_revenue_at_risk": round(float(high_risk_custs["monetary"].sum()), 2),
            "illustrative_10pct_of_history": round(float(high_risk_custs["monetary"].sum() * 0.10), 2),
        },
        "avg_month1_retention_pct": round(float(retention_df[1].dropna().mean()), 2),
    }

    with open(REPORTS_DIR / "insights_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, default=str)

    print("Analysis & Churn Modeling completed successfully.")
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()

