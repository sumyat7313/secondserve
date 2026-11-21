"""Generate reproducible, clearly synthetic daily bakery sales history."""
from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from backend.app.services.data_pipeline import normalize_sales_frame


PRODUCTS = [
    {"name": "Butter Croissant", "base": 42, "price": 3.50, "cost": 1.05, "category": "pastry"},
    {"name": "Sourdough Loaf", "base": 23, "price": 7.20, "cost": 2.55, "category": "bread"},
    {"name": "Blueberry Muffin", "base": 29, "price": 3.80, "cost": 1.20, "category": "pastry"},
    {"name": "Cinnamon Roll", "base": 18, "price": 4.20, "cost": 1.40, "category": "pastry"},
    {"name": "Baguette", "base": 26, "price": 4.00, "cost": 1.10, "category": "bread"},
    {"name": "Pain au Chocolat", "base": 24, "price": 4.10, "cost": 1.35, "category": "pastry"},
    {"name": "Focaccia Slice", "base": 16, "price": 4.50, "cost": 1.65, "category": "savoury"},
    {"name": "Banana Bread Slice", "base": 15, "price": 3.60, "cost": 1.10, "category": "cake"},
]

WEEKDAY_FACTORS = {
    0: 0.82,  # Monday
    1: 0.88,
    2: 0.92,
    3: 0.96,
    4: 1.08,
    5: 1.30,  # Saturday
    6: 1.18,  # Sunday
}


def generate_sales(days: int = 120, seed: int = 42, end_date: date | None = None) -> pd.DataFrame:
    if days < 30:
        raise ValueError("Generate at least 30 days so weekday patterns can be demonstrated.")
    rng = np.random.default_rng(seed)
    final_day = end_date or (date.today() - timedelta(days=1))
    dates = pd.date_range(end=final_day, periods=days, freq="D")
    rows: list[dict] = []

    for product_index, product in enumerate(PRODUCTS):
        product_bias = 1.0 + (product_index - 3.5) * 0.008
        for day_index, timestamp in enumerate(dates):
            weekday_factor = WEEKDAY_FACTORS[timestamp.dayofweek]
            gradual_trend = 1.0 + 0.00045 * day_index
            promotion = bool(rng.random() < (0.075 if timestamp.dayofweek < 5 else 0.11))
            promo_factor = 1.14 if promotion else 1.0
            expected_demand = product["base"] * product_bias * weekday_factor * gradual_trend * promo_factor

            actual_demand = max(0, int(round(expected_demand * rng.normal(1.0, 0.16))))
            planned_production = expected_demand * rng.normal(1.105, 0.115)
            # A small number of operationally constrained days create realistic stockouts.
            if rng.random() < 0.045:
                planned_production *= rng.uniform(0.72, 0.91)
            units_produced = max(0, int(round(planned_production)))
            units_sold = min(actual_demand, units_produced)
            discarded_units = max(0, units_produced - units_sold)
            stockout_flag = units_sold < actual_demand

            rows.append(
                {
                    "date": timestamp.date().isoformat(),
                    "product_name": product["name"],
                    "units_sold": units_sold,
                    "selling_price": product["price"],
                    "production_cost": product["cost"],
                    "promotion": promotion,
                    "units_produced": units_produced,
                    "opening_stock": 0,
                    "discarded_units": discarded_units,
                    "stockout_flag": stockout_flag,
                }
            )

    return normalize_sales_frame(pd.DataFrame(rows))


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate SecondServe synthetic bakery sales data")
    parser.add_argument("--days", type=int, default=120, help="Number of historical days (default: 120)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility")
    parser.add_argument("--end-date", type=date.fromisoformat, default=None, help="Last date, YYYY-MM-DD")
    parser.add_argument("--output", type=Path, default=Path("data/sales.csv"), help="Output CSV path")
    args = parser.parse_args()

    frame = generate_sales(days=args.days, seed=args.seed, end_date=args.end_date)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(args.output, index=False, date_format="%Y-%m-%d")
    print(f"Generated {len(frame):,} synthetic rows for {frame['product_name'].nunique()} products.")
    print(f"Date range: {frame['date'].min().date()} to {frame['date'].max().date()}")
    print(f"Saved to: {args.output.resolve()}")
    print("Reminder: this is simulated data, not actual bakery operating data.")


if __name__ == "__main__":
    main()
