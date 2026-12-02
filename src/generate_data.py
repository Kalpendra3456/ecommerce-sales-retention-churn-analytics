"""Generate realistic, intentionally messy e-commerce raw CSV datasets.

Creates four raw tables under data/raw/:
- customers.csv
- products.csv
- orders.csv
- order_items.csv

Includes realistic seasonality, customer churn dynamics, and common data-quality
defects (duplicates, nulls, inconsistent casing, mixed date formats, invalid
quantities/prices, and orphan foreign keys) for the ETL pipeline to audit and clean.
"""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd
from faker import Faker


SEED = 42
PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"


def build_customers(rng: np.random.Generator, fake: Faker, n_customers: int = 2500) -> pd.DataFrame:
    """Create customer master records with realistic channels and regions."""
    regions = ["North America", "Europe", "Asia-Pacific", "Latin America"]
    region_probs = [0.42, 0.28, 0.20, 0.10]
    channels = ["Organic Search", "Paid Social", "Email & Referral", "Direct"]
    channel_probs = [0.35, 0.30, 0.22, 0.13]
    tiers = ["Standard", "Silver", "Gold"]
    tier_probs = [0.65, 0.25, 0.10]

    signup_dates = pd.to_datetime("2023-09-01") + pd.to_timedelta(
        rng.integers(0, 790, size=n_customers), unit="D"
    )

    rows = []
    for idx in range(1, n_customers + 1):
        cid = f"CUST-{idx:05d}"
        name = fake.name()
        rows.append(
            {
                "customer_id": cid,
                "customer_name": name,
                "email": f"user{idx}@{fake.free_email_domain()}",
                "region": rng.choice(regions, p=region_probs),
                "acquisition_channel": rng.choice(channels, p=channel_probs),
                "loyalty_tier": rng.choice(tiers, p=tier_probs),
                "signup_date": signup_dates[idx - 1].strftime("%Y-%m-%d"),
            }
        )

    df = pd.DataFrame(rows)

    # Inject messy real-world defects
    mess_idx_case = rng.choice(df.index, size=45, replace=False)
    df.loc[mess_idx_case, "region"] = df.loc[mess_idx_case, "region"].str.lower() + " "

    mess_idx_null_email = rng.choice(df.index, size=38, replace=False)
    df.loc[mess_idx_null_email, "email"] = np.nan

    mess_idx_null_region = rng.choice(df.index, size=20, replace=False)
    df.loc[mess_idx_null_region, "region"] = np.nan

    # Duplicate 35 customer rows
    dups = df.sample(n=35, random_state=SEED)
    df = pd.concat([df, dups], ignore_index=True)
    return df


def build_products(rng: np.random.Generator) -> pd.DataFrame:
    """Create a 60-SKU catalog across 5 categories with realistic margin profiles."""
    catalog = {
        "Electronics": (12, (45, 420), (0.58, 0.72)),
        "Home & Kitchen": (12, (22, 190), (0.48, 0.62)),
        "Fashion & Apparel": (14, (18, 140), (0.38, 0.54)),
        "Health & Beauty": (12, (12, 85), (0.30, 0.45)),
        "Sports & Outdoors": (10, (25, 240), (0.46, 0.60)),
    }
    adjectives = ["Pro", "Essential", "Ultra", "Classic", "Compact", "Eco", "Smart", "Studio", "Prime", "Lite"]
    nouns = {
        "Electronics": ["Headphones", "Webcam", "Power Bank", "Smart Watch", "Speaker", "Keyboard", "USB Hub", "Monitor Light"],
        "Home & Kitchen": ["Coffee Maker", "Air Fryer", "Blender", "Knife Set", "Kettle", "Storage Rack", "Pan Set", "Lamp"],
        "Fashion & Apparel": ["Jacket", "Sneakers", "Backpack", "Hoodie", "Chinos", "Tote Bag", "Running Tee", "Sunglasses"],
        "Health & Beauty": ["Serum", "Moisturizer", "Electric Brush", "Sunscreen", "Hair Dryer", "Cleanser", "Vitamin Kit", "Mask"],
        "Sports & Outdoors": ["Yoga Mat", "Dumbbell Set", "Trail Pack", "Water Bottle", "Resistance Bands", "Camp Lantern", "Helmet"],
    }

    rows = []
    sku_num = 1
    for category, (count, price_range, cost_ratio_range) in catalog.items():
        for i in range(count):
            pid = f"PROD-{sku_num:04d}"
            price = round(float(rng.uniform(*price_range)), 2)
            cost_ratio = float(rng.uniform(*cost_ratio_range))
            cost = round(price * cost_ratio, 2)
            adj = adjectives[(sku_num + i) % len(adjectives)]
            noun = nouns[category][i % len(nouns[category])]
            rows.append(
                {
                    "product_id": pid,
                    "product_name": f"{adj} {noun} {sku_num}",
                    "category": category,
                    "list_price": price,
                    "unit_cost": cost,
                    "is_active": bool(rng.choice([True, True, True, False])),
                }
            )
            sku_num += 1

    df = pd.DataFrame(rows)

    # Inject inconsistent category casing & whitespace
    mess_idx = rng.choice(df.index, size=8, replace=False)
    df.loc[mess_idx[:4], "category"] = df.loc[mess_idx[:4], "category"].str.upper()
    df.loc[mess_idx[4:], "category"] = "  " + df.loc[mess_idx[4:], "category"].str.lower()
    return df


def build_orders_and_items(
    rng: np.random.Generator,
    customers_clean_ids: pd.DataFrame,
    products_clean: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Simulate 24 months of orders with seasonality, customer churn, and line items."""
    start_date = pd.Timestamp("2024-01-01")
    end_date = pd.Timestamp("2025-12-31")
    all_days = pd.date_range(start_date, end_date, freq="D")

    # Seasonal daily weight: Q4 surge (Nov-Dec) + mild 2025 growth
    day_weights = np.ones(len(all_days), dtype=float)
    for idx, dt in enumerate(all_days):
        if dt.month in (11, 12):
            day_weights[idx] *= 1.55
        elif dt.month in (6, 7):
            day_weights[idx] *= 1.12
        elif dt.month in (1, 2):
            day_weights[idx] *= 0.85
        if dt.year == 2025:
            day_weights[idx] *= 1.15
    day_weights /= day_weights.sum()

    # Assign each customer a behavioral profile (loyal, regular, one-time/churn-prone)
    cust_df = customers_clean_ids.drop_duplicates("customer_id").copy()
    cust_df["signup_dt"] = pd.to_datetime(cust_df["signup_date"])
    cust_profiles = rng.choice(["loyal", "regular", "at_risk"], size=len(cust_df), p=[0.22, 0.45, 0.33])
    cust_df["profile"] = cust_profiles

    # Customer propensity weights
    profile_orders = {"loyal": (5, 11), "regular": (2, 5), "at_risk": (1, 3)}
    payment_methods = ["Credit Card", "PayPal", "Apple Pay", "Debit Card"]
    payment_probs = [0.48, 0.24, 0.16, 0.12]

    prod_records = products_clean.to_dict("records")
    # Popularity weights across products
    prod_weights = rng.dirichlet(np.ones(len(prod_records)) * 1.4)

    order_rows = []
    item_rows = []
    order_counter = 1
    item_counter = 1

    for _, cust in cust_df.iterrows():
        low, high = profile_orders[cust["profile"]]
        n_orders = int(rng.integers(low, high + 1))

        # At-risk customers stop buying after mid-2025 (creates realistic churn pattern)
        cust_start = max(start_date, cust["signup_dt"])
        cust_end = pd.Timestamp("2025-07-15") if cust["profile"] == "at_risk" else end_date
        if cust_start >= cust_end:
            cust_start = start_date

        valid_mask = (all_days >= cust_start) & (all_days <= cust_end)
        valid_days = all_days[valid_mask]
        valid_weights = day_weights[valid_mask]
        valid_weights = valid_weights / valid_weights.sum()

        chosen_dates = rng.choice(valid_days, size=n_orders, replace=True, p=valid_weights)
        chosen_dates = np.sort(chosen_dates)

        for odt in chosen_dates:
            oid = f"ORD-{order_counter:06d}"
            order_counter += 1

            # Return & cancellation rates vary slightly by profile
            if cust["profile"] == "at_risk":
                status = rng.choice(["Completed", "Returned", "Cancelled"], p=[0.78, 0.14, 0.08])
            else:
                status = rng.choice(["Completed", "Returned", "Cancelled"], p=[0.90, 0.06, 0.04])

            shipping_cost = round(float(rng.choice([0.0, 4.99, 7.99, 12.99], p=[0.35, 0.30, 0.25, 0.10])), 2)
            order_rows.append(
                {
                    "order_id": oid,
                    "customer_id": cust["customer_id"],
                    "order_date": pd.Timestamp(odt).strftime("%Y-%m-%d"),
                    "order_status": status,
                    "payment_method": rng.choice(payment_methods, p=payment_probs),
                    "shipping_cost": shipping_cost,
                }
            )

            n_items = int(rng.choice([1, 2, 3, 4], p=[0.46, 0.32, 0.15, 0.07]))
            chosen_prods = rng.choice(len(prod_records), size=n_items, replace=False, p=prod_weights)
            for pidx in chosen_prods:
                prod = prod_records[int(pidx)]
                qty = int(rng.choice([1, 2, 3], p=[0.74, 0.20, 0.06]))
                discount = float(rng.choice([0.0, 0.05, 0.10, 0.15, 0.20], p=[0.52, 0.15, 0.16, 0.10, 0.07]))
                # Paid Social & Q4 have slightly higher discount probability
                if pd.Timestamp(odt).month in (11, 12) and discount == 0.0:
                    discount = float(rng.choice([0.0, 0.10, 0.15], p=[0.50, 0.30, 0.20]))

                item_rows.append(
                    {
                        "order_item_id": f"ITEM-{item_counter:07d}",
                        "order_id": oid,
                        "product_id": prod["product_id"],
                        "quantity": qty,
                        "unit_price": prod["list_price"],
                        "discount_pct": discount,
                    }
                )
                item_counter += 1

    orders_df = pd.DataFrame(order_rows)
    items_df = pd.DataFrame(item_rows)

    # Inject realistic dirty data into orders & order_items
    # 1) Mixed date formats
    slash_idx = rng.choice(orders_df.index, size=90, replace=False)
    orders_df.loc[slash_idx, "order_date"] = pd.to_datetime(orders_df.loc[slash_idx, "order_date"]).dt.strftime("%Y/%m/%d")

    # 2) Missing shipping_cost
    null_ship_idx = rng.choice(orders_df.index, size=65, replace=False)
    orders_df.loc[null_ship_idx, "shipping_cost"] = np.nan

    # 3) Inconsistent status casing
    status_mess_idx = rng.choice(orders_df.index, size=50, replace=False)
    orders_df.loc[status_mess_idx, "order_status"] = orders_df.loc[status_mess_idx, "order_status"].str.lower()

    # 4) Orphan orders (invalid customer_id)
    orphan_orders = orders_df.sample(n=12, random_state=SEED).copy()
    orphan_orders["order_id"] = [f"ORD-99{i:04d}" for i in range(1, 13)]
    orphan_orders["customer_id"] = "CUST-99999"
    orders_df = pd.concat([orders_df, orphan_orders], ignore_index=True)

    # 5) Duplicate order rows
    dup_orders = orders_df.sample(n=120, random_state=SEED + 1)
    orders_df = pd.concat([orders_df, dup_orders], ignore_index=True)

    # 6) Corrupt quantities / negative prices / missing discounts in order_items
    bad_qty_idx = rng.choice(items_df.index, size=35, replace=False)
    items_df.loc[bad_qty_idx, "quantity"] = -1

    bad_price_idx = rng.choice(items_df.index, size=25, replace=False)
    items_df.loc[bad_price_idx, "unit_price"] = 0.0

    null_disc_idx = rng.choice(items_df.index, size=110, replace=False)
    items_df.loc[null_disc_idx, "discount_pct"] = np.nan

    dup_items = items_df.sample(n=150, random_state=SEED + 2)
    items_df = pd.concat([items_df, dup_items], ignore_index=True)

    return orders_df, items_df


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    fake = Faker()
    Faker.seed(SEED)

    customers_df = build_customers(rng, fake, n_customers=2500)
    products_df = build_products(rng)

    # Pass cleaned reference IDs to simulator before messiness affects joins
    customers_ref = customers_df.drop_duplicates("customer_id")[["customer_id", "signup_date"]].copy()
    products_ref = products_df[["product_id", "list_price"]].copy()

    orders_df, items_df = build_orders_and_items(rng, customers_ref, products_ref)

    customers_df.to_csv(RAW_DIR / "customers.csv", index=False)
    products_df.to_csv(RAW_DIR / "products.csv", index=False)
    orders_df.to_csv(RAW_DIR / "orders.csv", index=False)
    items_df.to_csv(RAW_DIR / "order_items.csv", index=False)

    print(f"Generated raw datasets in {RAW_DIR}:")
    print(f"  customers.csv   : {len(customers_df):,} rows")
    print(f"  products.csv    : {len(products_df):,} rows")
    print(f"  orders.csv      : {len(orders_df):,} rows")
    print(f"  order_items.csv : {len(items_df):,} rows")


if __name__ == "__main__":
    main()

