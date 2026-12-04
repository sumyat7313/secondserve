"""Forecast-led intraday surplus estimation for bakery products.

The service prorates the daily forecast across the remaining trading hours.
When an operator supplies sales-to-date, it adjusts the remaining forecast by
a bounded sales-pace factor. This is a transparent MVP assumption, not a
minute-by-minute demand model.
"""
from __future__ import annotations

from datetime import date
from math import ceil
from typing import Any

import pandas as pd

from backend.app.services.dates import first_forecast_date
from backend.app.services.data_pipeline import normalize_sales_frame
from backend.app.services.forecasting import forecast_next_days

MODEL_NAME = "intraday_forecast_surplus_projection"
MIN_PACE_FACTOR = 0.5
MAX_PACE_FACTOR = 1.5


def _median_or_none(values: pd.Series) -> float | None:
    cleaned = pd.to_numeric(values, errors="coerce").dropna()
    if cleaned.empty:
        return None
    return float(cleaned.median())


def build_surplus_analysis(
    sales: pd.DataFrame,
    *,
    analysis_date: date | str | None = None,
    hours_elapsed: float = 6.0,
    operating_hours: float = 10.0,
    inventory_inputs: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Estimate likely end-of-day surplus from a full-day demand forecast.

    `current_stock` is the physical quantity currently on hand (after today's
    sales). `units_sold_today` is optional and is used only to adjust the pace
    of the remaining-demand estimate.
    """
    if operating_hours <= 0:
        raise ValueError("Operating hours must be greater than zero.")
    if hours_elapsed < 0 or hours_elapsed > operating_hours:
        raise ValueError("Hours elapsed must be between zero and operating hours.")

    canonical = normalize_sales_frame(sales)
    latest_sales_date = pd.Timestamp(canonical["date"].max()).normalize()
    earliest_forecast_date = pd.Timestamp(first_forecast_date()).normalize()
    # Forecasts begin on the next bakery day, or the day after the last sale
    # if that is later. Do not treat the gap since the last sale as extra
    # horizon days; the forecast engine already starts at this date.
    forecast_start = max(earliest_forecast_date, latest_sales_date + pd.Timedelta(days=1))

    if analysis_date is None:
        target_date = forecast_start
    else:
        target_date = pd.Timestamp(analysis_date).normalize()

        if target_date <= latest_sales_date:
            raise ValueError(
                "Analysis date must be after the latest recorded sales date."
            )

        if target_date < forecast_start:
            raise ValueError(
                "Analysis date must not be before the next forecast date."
            )

        if target_date > forecast_start + pd.Timedelta(days=13):
            raise ValueError(
                "Analysis date must be within the 14-day forecast window."
            )

    day_offset = int((target_date - forecast_start).days) + 1

    forecast_payload = forecast_next_days(
        canonical,
        horizon_days=day_offset,
    )

    forecast_rows = {
        row["product_name"]: row
        for row in forecast_payload["forecasts"]
        if row["date"] == target_date.date().isoformat()
    }
    if not forecast_rows:
        raise ValueError("No demand forecast is available for the selected analysis date.")

    inputs = inventory_inputs or {}
    hours_remaining = max(0.0, float(operating_hours) - float(hours_elapsed))
    elapsed_fraction = float(hours_elapsed) / float(operating_hours)
    remaining_fraction = hours_remaining / float(operating_hours)
    products: list[dict[str, Any]] = []

    for product_name in sorted(forecast_rows):
        forecast_row = forecast_rows[product_name]
        product_rows = canonical[canonical["product_name"] == product_name]
        recent_rows = product_rows[product_rows["date"] >= latest_sales_date - pd.Timedelta(27, unit="D")]
        selling_price = _median_or_none(recent_rows["selling_price"])
        item_input = inputs.get(product_name)

        predicted = float(forecast_row["predicted_demand"])
        lower = float(forecast_row["lower_bound"])
        upper = float(forecast_row["upper_bound"])
        common: dict[str, Any] = {
            "analysis_date": target_date.date().isoformat(),
            "product_name": product_name,
            "predicted_daily_demand": round(predicted, 1),
            "daily_lower_bound": round(lower, 1),
            "daily_upper_bound": round(upper, 1),
            "selling_price": round(selling_price, 2) if selling_price is not None else None,
            "current_stock": None,
            "units_sold_today": None,
            "expected_remaining_sales": None,
            "pace_factor": 1.0,
            "pace_factor_applied": False,
            "projected_surplus_units": None,
            "projected_stockout_units": None,
            "markdown_discount_pct": None,
            "suggested_markdown_price": None,
            "training_observations": int(forecast_row["training_observations"]),
        }

        if item_input is None or item_input.get("current_stock") is None:
            products.append({
                **common,
                "status": "needs_inventory",
                "recommendation": "Enter a current physical stock count to estimate potential surplus.",
                "redistribution_review_required": False,
            })
            continue

        current_stock = int(item_input["current_stock"])
        units_sold_today_value = item_input.get("units_sold_today")
        units_sold_today = int(units_sold_today_value) if units_sold_today_value is not None else None
        pace_factor = 1.0
        pace_factor_applied = False
        expected_sales_so_far = predicted * elapsed_fraction

        # Avoid unstable pace ratios early in the day when the expected
        # cumulative volume is less than one unit.
        if units_sold_today is not None and expected_sales_so_far >= 1.0:
            raw_pace_factor = units_sold_today / expected_sales_so_far
            pace_factor = min(MAX_PACE_FACTOR, max(MIN_PACE_FACTOR, raw_pace_factor))
            pace_factor_applied = True

        expected_remaining = max(0.0, predicted * remaining_fraction * pace_factor)
        conservative_remaining_units = int(ceil(expected_remaining))
        projected_surplus = max(0, current_stock - conservative_remaining_units)
        projected_stockout = max(0, conservative_remaining_units - current_stock)
        discount_pct = float(item_input.get("markdown_discount_pct", 15.0))
        suggested_markdown_price = (
            round(selling_price * (1.0 - discount_pct / 100.0), 2)
            if selling_price is not None and projected_surplus > 0
            else None
        )

        if projected_surplus > 0:
            status = "action_recommended"
            recommendation = (
                f"Review a markdown for up to {projected_surplus} units. "
                "A coordinator may also review eligible redistribution options."
            )
        elif projected_stockout > 0:
            status = "stockout_risk"
            recommendation = (
                f"Current stock may be short by about {projected_stockout} units "
                "against estimated remaining demand."
            )
        else:
            status = "balanced"
            recommendation = "Current stock is broadly aligned with estimated remaining demand."

        products.append({
            **common,
            "current_stock": current_stock,
            "units_sold_today": units_sold_today,
            "expected_remaining_sales": round(expected_remaining, 1),
            "pace_factor": round(pace_factor, 2),
            "pace_factor_applied": pace_factor_applied,
            "projected_surplus_units": projected_surplus,
            "projected_stockout_units": projected_stockout,
            "markdown_discount_pct": round(discount_pct, 1),
            "suggested_markdown_price": suggested_markdown_price,
            "status": status,
            "recommendation": recommendation,
            "redistribution_review_required": projected_surplus > 0,
        })

    analysed = [row for row in products if row["current_stock"] is not None]
    surplus_rows = [row for row in analysed if int(row["projected_surplus_units"] or 0) > 0]
    stockout_rows = [row for row in analysed if row["status"] == "stockout_risk"]
    missing_inventory = [row for row in products if row["status"] == "needs_inventory"]

    return {
        "model": MODEL_NAME,
        "generated_at": pd.Timestamp.utcnow().isoformat(),
        "analysis_date": target_date.date().isoformat(),
        "last_observed_date": latest_sales_date.date().isoformat(),
        "hours_elapsed": round(float(hours_elapsed), 2),
        "operating_hours": round(float(operating_hours), 2),
        "hours_remaining": round(hours_remaining, 2),
        "data_source": "provided_sales_frame",
        "total_products": len(products),
        "analysed_products": len(analysed),
        "products_with_surplus": len(surplus_rows),
        "products_at_stockout_risk": len(stockout_rows),
        "products_needing_inventory": len(missing_inventory),
        "total_projected_surplus_units": int(sum(int(row["projected_surplus_units"] or 0) for row in surplus_rows)),
        "products": products,
        "assumptions": [
            "The full-day forecast is prorated evenly across the stated operating hours because hourly point-of-sale history is not yet available.",
            "If sales-to-date is entered and enough trading time has elapsed, the remaining forecast is adjusted by a pace factor bounded between 0.5x and 1.5x.",
            "Current stock must be a physical count of units still available now; do not enter opening stock or units already sold.",
            "Projected surplus is conservative: current stock minus the ceiling of estimated remaining sales, floored at zero.",
            "Markdown prices are suggestions based on the operator-entered discount and historical median selling price.",
            "The system does not determine food safety, shelf life, donation eligibility or recipient suitability. A responsible person must verify these before any redistribution.",
        ],
        "disclaimer": "Prototype decision support. Verify physical stock, trading hours, pricing, shelf life and food-handling requirements. Recommendations are not automatic markdowns or donation approvals.",
    }
