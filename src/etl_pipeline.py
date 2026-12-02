"""End-to-end ETL pipeline: clean raw e-commerce CSVs, audit quality, load SQLite, and export Star Schema.

Outputs:
- data/processed/ecommerce.db (normalized tables + star schema tables)
- data/processed/quarantine_*.csv (rejected orphan/corrupt rows)
- data/star_schema/dim_customers.csv, dim_products.csv, dim_date.csv, fact_sales.csv
- data/star_schema/ecommerce_star_schema.xlsx
- reports/data_quality_report.md & reports/data_quality_audit.json
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
STAR_DIR = PROJECT_ROOT / "data" / "star_schema"
REPORTS_DIR = PROJECT_ROOT / "reports"


def clean_customers(df_raw: pd.DataFrame, audit: dict) -> pd.DataFrame:
    """Deduplicate, standardize region casing, and impute missing customer attributes."""
    df = df_raw.copy()
    raw_count = len(df)

    df = df.drop_duplicates(subset=["customer_id"], keep="first").copy()
    dups_removed = raw_count - len(df)

    # Standardize region casing/whitespace and impute nulls
    null_region_count = int(df["region"].isna().sum())
    df["region_clean"] = df["region"].fillna("Unknown").astype(str).str.strip().str.title()
    # Fix Asia-Pacific title casing
    df["region_clean"] = df["region_clean"].replace({"Asia-Pacific": "Asia-Pacific", "Unknown": "Unknown"})
    casing_fixed = int((df["region"].fillna("") != df["region_clean"]).sum() - null_region_count)
    df["region"] = df["region_clean"]
    df = df.drop(columns=["region_clean"])

    null_email_count = int(df["email"].isna().sum())
    df["has_valid_email"] = ~df["email"].isna()
    df["email"] = df["email"].fillna("missing@unknown.local").astype(str).str.strip().str.lower()

    df["signup_date"] = pd.to_datetime(df["signup_date"], format="mixed").dt.strftime("%Y-%m-%d")

    audit["customers"] = {
        "raw_rows": raw_count,
        "clean_rows": len(df),
        "duplicates_removed": dups_removed,
        "regions_standardized": max(0, casing_fixed),
        "null_regions_imputed": null_region_count,
        "null_emails_imputed": null_email_count,
    }
    return df


def clean_products(df_raw: pd.DataFrame, audit: dict) -> pd.DataFrame:
    """Deduplicate products and normalize category formatting."""
    df = df_raw.copy()
    raw_count = len(df)

    df = df.drop_duplicates(subset=["product_id"], keep="first").copy()
    orig_cat = df["category"].astype(str)
    clean_cat = orig_cat.str.strip().str.title().str.replace(" & ", " & ", regex=False)
    # Title() turns "&" cleanly, e.g., "Home & Kitchen"
    casing_fixed = int((orig_cat != clean_cat).sum())
    df["category"] = clean_cat
    df["unit_margin"] = (df["list_price"] - df["unit_cost"]).round(2)
    df["margin_pct"] = ((df["unit_margin"] / df["list_price"]) * 100).round(2)

    audit["products"] = {
        "raw_rows": raw_count,
        "clean_rows": len(df),
        "categories_standardized": casing_fixed,
    }
    return df


def clean_orders(
    df_raw: pd.DataFrame,
    valid_customer_ids: set[str],
    audit: dict,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Deduplicate orders, parse mixed date formats, impute shipping, and quarantine orphans."""
    df = df_raw.copy()
    raw_count = len(df)

    df = df.drop_duplicates(subset=["order_id"], keep="first").copy()
    dups_removed = raw_count - len(df)

    # Normalize mixed date formats
    slash_dates = int(df["order_date"].astype(str).str.contains("/", regex=False).sum())
    df["order_date"] = pd.to_datetime(df["order_date"], format="mixed").dt.strftime("%Y-%m-%d")

    # Normalize status casing
    orig_status = df["order_status"].astype(str)
    df["order_status"] = orig_status.str.strip().str.title()
    status_fixed = int((orig_status != df["order_status"]).sum())

    # Impute missing shipping_cost with median
    null_ship = int(df["shipping_cost"].isna().sum())
    median_ship = float(df["shipping_cost"].median())
    df["shipping_cost"] = df["shipping_cost"].fillna(median_ship).round(2)

    # Quarantine orphan customer references
    orphan_mask = ~df["customer_id"].isin(valid_customer_ids)
    quarantine_df = df.loc[orphan_mask].copy()
    quarantine_df["quarantine_reason"] = "Orphan customer_id"
    df_clean = df.loc[~orphan_mask].copy()

    audit["orders"] = {
        "raw_rows": raw_count,
        "clean_rows": len(df_clean),
        "duplicates_removed": dups_removed,
        "mixed_dates_normalized": slash_dates,
        "statuses_standardized": status_fixed,
        "null_shipping_imputed": null_ship,
        "orphan_orders_quarantined": len(quarantine_df),
    }
    return df_clean, quarantine_df


def clean_order_items(
    df_raw: pd.DataFrame,
    valid_order_ids: set[str],
    valid_product_ids: set[str],
    audit: dict,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Deduplicate order items, impute missing discounts, and quarantine invalid amounts/FKs."""
    df = df_raw.copy()
    raw_count = len(df)

    df = df.drop_duplicates(subset=["order_item_id"], keep="first").copy()
    dups_removed = raw_count - len(df)

    null_disc = int(df["discount_pct"].isna().sum())
    df["discount_pct"] = df["discount_pct"].fillna(0.0).astype(float)

    invalid_qty = df["quantity"] <= 0
    invalid_price = df["unit_price"] <= 0
    invalid_fk = (~df["order_id"].isin(valid_order_ids)) | (~df["product_id"].isin(valid_product_ids))

    bad_mask = invalid_qty | invalid_price | invalid_fk
    quarantine_df = df.loc[bad_mask].copy()
    reasons = np.where(
        invalid_qty[bad_mask],
        "Non-positive quantity",
        np.where(invalid_price[bad_mask], "Non-positive unit_price", "Orphan order_id/product_id"),
    )
    quarantine_df["quarantine_reason"] = reasons
    df_clean = df.loc[~bad_mask].copy()

    audit["order_items"] = {
        "raw_rows": raw_count,
        "clean_rows": len(df_clean),
        "duplicates_removed": dups_removed,
        "null_discounts_imputed": null_disc,
        "invalid_quantity_quarantined": int(invalid_qty.sum()),
        "invalid_price_quarantined": int(invalid_price.sum()),
        "orphan_items_quarantined": int((invalid_fk & ~invalid_qty & ~invalid_price).sum()),
        "total_quarantined": len(quarantine_df),
    }
    return df_clean, quarantine_df


def build_star_schema(
    customers: pd.DataFrame,
    products: pd.DataFrame,
    orders: pd.DataFrame,
    order_items: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """Construct Power BI / Tableau Star Schema dimensions and fact_sales table."""
    dim_customers = customers[
        [
            "customer_id",
            "customer_name",
            "region",
            "acquisition_channel",
            "loyalty_tier",
            "signup_date",
            "has_valid_email",
        ]
    ].copy()

    dim_products = products[
        [
            "product_id",
            "product_name",
            "category",
            "list_price",
            "unit_cost",
            "unit_margin",
            "margin_pct",
            "is_active",
        ]
    ].copy()

    min_dt = pd.to_datetime(orders["order_date"]).min()
    max_dt = pd.to_datetime(orders["order_date"]).max()
    calendar = pd.date_range(min_dt, max_dt, freq="D")
    dim_date = pd.DataFrame({"full_date": calendar.strftime("%Y-%m-%d")})
    dim_date["date_key"] = calendar.strftime("%Y%m%d").astype(int)
    dim_date["year"] = calendar.year
    dim_date["quarter"] = "Q" + calendar.quarter.astype(str)
    dim_date["month_num"] = calendar.month
    dim_date["month_name"] = calendar.strftime("%b")
    dim_date["year_month"] = calendar.strftime("%Y-%m")
    dim_date["week_of_year"] = calendar.isocalendar().week.astype(int).values
    dim_date["day_name"] = calendar.strftime("%a")
    dim_date["is_weekend"] = calendar.dayofweek.isin([5, 6])

    fact = order_items.merge(
        orders[["order_id", "customer_id", "order_date", "order_status", "payment_method", "shipping_cost"]],
        on="order_id",
        how="inner",
    ).merge(
        products[["product_id", "unit_cost"]],
        on="product_id",
        how="left",
    )

    fact["date_key"] = pd.to_datetime(fact["order_date"]).dt.strftime("%Y%m%d").astype(int)
    fact["gross_amount"] = (fact["quantity"] * fact["unit_price"]).round(2)
    fact["discount_amount"] = (fact["gross_amount"] * fact["discount_pct"]).round(2)
    fact["net_revenue"] = np.where(
        fact["order_status"] == "Completed",
        (fact["gross_amount"] - fact["discount_amount"]).round(2),
        0.0,
    )
    fact["cogs"] = np.where(
        fact["order_status"] == "Completed",
        (fact["quantity"] * fact["unit_cost"]).round(2),
        0.0,
    )
    fact["gross_profit"] = (fact["net_revenue"] - fact["cogs"]).round(2)
    fact["is_completed"] = (fact["order_status"] == "Completed").astype(int)
    fact["is_returned"] = (fact["order_status"] == "Returned").astype(int)
    fact["is_cancelled"] = (fact["order_status"] == "Cancelled").astype(int)

    fact_sales = fact[
        [
            "order_item_id",
            "order_id",
            "date_key",
            "order_date",
            "customer_id",
            "product_id",
            "order_status",
            "payment_method",
            "quantity",
            "unit_price",
            "discount_pct",
            "gross_amount",
            "discount_amount",
            "net_revenue",
            "cogs",
            "gross_profit",
            "shipping_cost",
            "is_completed",
            "is_returned",
            "is_cancelled",
        ]
    ].copy()

    return {
        "dim_customers": dim_customers,
        "dim_products": dim_products,
        "dim_date": dim_date,
        "fact_sales": fact_sales,
    }


def write_quality_report(audit: dict) -> None:
    """Save structured JSON and human-readable markdown Data Quality Audit Report."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(REPORTS_DIR / "data_quality_audit.json", "w", encoding="utf-8") as f:
        json.dump(audit, f, indent=2)

    c = audit["customers"]
    p = audit["products"]
    o = audit["orders"]
    oi = audit["order_items"]

    md = f"""# Data Quality Audit Report

Generated automatically by `src/etl_pipeline.py`.

## Summary: Raw vs. Clean Row Counts

| Table | Raw Rows | Clean Rows | Duplicates Removed | Quarantined Rows |
|---|---:|---:|---:|---:|
| `customers` | {c['raw_rows']:,} | {c['clean_rows']:,} | {c['duplicates_removed']:,} | 0 |
| `products` | {p['raw_rows']:,} | {p['clean_rows']:,} | 0 | 0 |
| `orders` | {o['raw_rows']:,} | {o['clean_rows']:,} | {o['duplicates_removed']:,} | {o['orphan_orders_quarantined']:,} |
| `order_items` | {oi['raw_rows']:,} | {oi['clean_rows']:,} | {oi['duplicates_removed']:,} | {oi['total_quarantined']:,} |

## Remediation Actions Taken

- **Customers**: Standardized **{c['regions_standardized']}** inconsistent region strings, imputed **{c['null_regions_imputed']}** missing regions as `Unknown`, and flagged/imputed **{c['null_emails_imputed']}** missing emails.
- **Products**: Standardized **{p['categories_standardized']}** category labels (whitespace/casing).
- **Orders**: Normalized **{o['mixed_dates_normalized']}** slash-formatted dates (`YYYY/MM/DD` -> `YYYY-MM-DD`), standardized **{o['statuses_standardized']}** order status labels, imputed **{o['null_shipping_imputed']}** missing shipping costs with median, and quarantined **{o['orphan_orders_quarantined']}** orphan orders.
- **Order Items**: Imputed **{oi['null_discounts_imputed']}** null discounts as `0.0`, quarantined **{oi['invalid_quantity_quarantined']}** non-positive quantity rows, **{oi['invalid_price_quarantined']}** non-positive price rows, and **{oi['orphan_items_quarantined']}** orphan line items.
"""
    (REPORTS_DIR / "data_quality_report.md").write_text(md, encoding="utf-8")


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    STAR_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    raw_customers = pd.read_csv(RAW_DIR / "customers.csv")
    raw_products = pd.read_csv(RAW_DIR / "products.csv")
    raw_orders = pd.read_csv(RAW_DIR / "orders.csv")
    raw_items = pd.read_csv(RAW_DIR / "order_items.csv")

    audit: dict = {}
    customers = clean_customers(raw_customers, audit)
    products = clean_products(raw_products, audit)
    orders, q_orders = clean_orders(raw_orders, set(customers["customer_id"]), audit)
    order_items, q_items = clean_order_items(
        raw_items,
        set(orders["order_id"]),
        set(products["product_id"]),
        audit,
    )

    # Save quarantine logs
    q_orders.to_csv(PROCESSED_DIR / "quarantine_orders.csv", index=False)
    q_items.to_csv(PROCESSED_DIR / "quarantine_order_items.csv", index=False)

    # Build Star Schema
    star_tables = build_star_schema(customers, products, orders, order_items)

    # Export Star Schema CSVs
    for name, df in star_tables.items():
        df.to_csv(STAR_DIR / f"{name}.csv", index=False)

    # Export Star Schema Excel workbook for Power BI / Tableau
    xlsx_path = STAR_DIR / "ecommerce_star_schema.xlsx"
    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        for name, df in star_tables.items():
            df.to_excel(writer, sheet_name=name, index=False)

    # Load normalized + star schema tables into SQLite
    db_path = PROCESSED_DIR / "ecommerce.db"
    if db_path.exists():
        db_path.unlink()

    with sqlite3.connect(db_path) as conn:
        customers.to_sql("customers", conn, index=False, if_exists="replace")
        products.to_sql("products", conn, index=False, if_exists="replace")
        orders.to_sql("orders", conn, index=False, if_exists="replace")
        order_items.to_sql("order_items", conn, index=False, if_exists="replace")
        for name, df in star_tables.items():
            df.to_sql(name, conn, index=False, if_exists="replace")

        # Create helpful indexes for analytical SQL performance
        conn.execute("CREATE INDEX idx_orders_customer ON orders(customer_id);")
        conn.execute("CREATE INDEX idx_orders_date ON orders(order_date);")
        conn.execute("CREATE INDEX idx_items_order ON order_items(order_id);")
        conn.execute("CREATE INDEX idx_fact_date ON fact_sales(date_key);")
        conn.execute("CREATE INDEX idx_fact_customer ON fact_sales(customer_id);")
        conn.commit()

    write_quality_report(audit)

    print("ETL pipeline completed successfully:")
    print(f"  SQLite DB       : {db_path}")
    print(f"  Star Schema CSV : {STAR_DIR}")
    print(f"  Star Schema XLSX: {xlsx_path}")
    print(f"  Quality Report  : {REPORTS_DIR / 'data_quality_report.md'}")


if __name__ == "__main__":
    main()

