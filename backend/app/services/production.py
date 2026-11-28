"""Inventory-aware production planning using a newsvendor quantile.

The demand distribution is estimated by bootstrapping chronological backtest
residuals around the selected day's baseline forecast. If there are too few
product-specific residuals, the forecast's approximate 10th/90th percentile
interval is used as a normal approximation.
"""
from __future__ import annotations

from datetime import date
from math import ceil
from statistics import NormalDist
from typing import Any

import numpy as np
import pandas as pd

from backend.app.services.data_pipeline import normalize_sales_frame
from backend.app.services.dates import app_today
from backend.app.services.forecasting import chronological_backtest, forecast_next_days

MODEL_NAME = "newsvendor_empirical_residual_quantile"
MIN_PRODUCT_RESIDUALS = 5


def _median_or_none(values: pd.Series) -> float | None:
    cleaned = pd.to_numeric(values, errors="coerce").dropna()
    if cleaned.empty:
        return None
    return float(cleaned.median())


def _latest_inventory(product_rows: pd.DataFrame) -> tuple[int | None, str]:
    """Estimate closing stock from the latest complete daily inventory record.

    This is only a starting estimate. The operator should verify it against a
    physical stock count before accepting a production plan.
    """
    latest = product_rows.sort_values("date").iloc[-1]
    required = ["opening_stock", "units_produced", "units_sold", "discarded_units"]
    if any(pd.isna(latest[column]) for column in required):
        return None, "not_recorded"
    estimated = (
        int(latest["opening_stock"])
        + int(latest["units_produced"])
        - int(latest["units_sold"])
        - int(latest["discarded_units"])
    )
    return max(0, estimated), "latest_sales_record_estimate"


def _demand_quantile(
    point_forecast: float,
    lower_bound: float,
    upper_bound: float,
    product_residuals: list[float],
    global_residuals: list[float],
    critical_ratio: float,
) -> tuple[int, str]:
    """Return an integer order-up-to quantity and its uncertainty source."""
    residuals = product_residuals
    source = "product_backtest_residuals"
    if len(residuals) < MIN_PRODUCT_RESIDUALS:
        residuals = global_residuals
        source = "global_backtest_residuals"

    if len(residuals) >= MIN_PRODUCT_RESIDUALS:
        scenarios = np.maximum(0.0, point_forecast + np.asarray(residuals, dtype=float))
        quantile_value = float(np.quantile(scenarios, critical_ratio))
        return max(0, int(ceil(quantile_value))), source

    # lower/upper are approximate 10th/90th percentiles. Under a normal
    # approximation their distance is 2 * 1.28155 standard deviations.
    sigma = max(0.0, (upper_bound - lower_bound) / (2.0 * 1.281551565545))
    z_score = NormalDist().inv_cdf(min(0.999, max(0.001, critical_ratio)))
    quantile_value = max(0.0, point_forecast + sigma * z_score)
    return max(0, int(ceil(quantile_value))), "forecast_interval_normal_approximation"


def build_production_plan(
    sales: pd.DataFrame,
    *,
    production_date: date | str | None = None,
    inventory_overrides: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create an explainable production plan for one forecast date.

    Unit underage cost is the lost contribution margin (selling price minus
    production cost). Unit overage cost is production cost minus salvage value.
    The optimiser chooses the corresponding quantile of forecast demand.
    """
    canonical = normalize_sales_frame(sales)
    latest_sales_date = pd.Timestamp(canonical["date"].max()).normalize()
    today = pd.Timestamp(app_today()).normalize()
    earliest_plan_date = max(
        today + pd.Timedelta(days=1),
        latest_sales_date + pd.Timedelta(days=1),
    )
    latest_allowed_date = today + pd.Timedelta(days=14)

    if production_date is None:
        target_date = earliest_plan_date
    else:
        target_date = pd.Timestamp(production_date).normalize()
        if target_date <= latest_sales_date:
                    raise ValueError("Production date must be after the latest recorded sales date.")
        if target_date <= today:
            raise ValueError("Production date must be after today in the configured app timezone.")
        if target_date > latest_allowed_date:
            raise ValueError("Production date must be within the next 14 calendar days.")

    day_offset = int((target_date - earliest_plan_date).days) + 1
    forecast_payload = forecast_next_days(
        canonical,
        horizon_days=day_offset,
        start_date=earliest_plan_date.date(),
    )
    day_forecasts = {
        row["product_name"]: row
        for row in forecast_payload["forecasts"]
        if row["date"] == target_date.date().isoformat()
    }
    if not day_forecasts:
        raise ValueError("No forecast is available for the selected production date.")

    try:
        backtest_payload = chronological_backtest(canonical, test_days=28)
        backtest_rows = backtest_payload.get("predictions", [])
    except ValueError:
        backtest_rows = []

    residuals_by_product: dict[str, list[float]] = {}
    global_residuals: list[float] = []
    for row in backtest_rows:
        residual = float(row["actual"]) - float(row["predicted"])
        residuals_by_product.setdefault(str(row["product_name"]), []).append(residual)
        global_residuals.append(residual)

    overrides = inventory_overrides or {}
    products: list[dict[str, Any]] = []

    for product_name in sorted(day_forecasts):
        forecast_row = day_forecasts[product_name]
        product_rows = canonical[canonical["product_name"] == product_name].sort_values("date")
        recent_rows = product_rows[product_rows["date"] >= latest_sales_date - pd.Timedelta(27, unit="D")]
        selling_price = _median_or_none(recent_rows["selling_price"])
        production_cost = _median_or_none(recent_rows["production_cost"])

        estimated_stock, estimated_stock_source = _latest_inventory(product_rows)
        override = overrides.get(product_name, {})
        if "usable_inventory" in override and override["usable_inventory"] is not None:
            usable_inventory = int(override["usable_inventory"])
            inventory_source = "operator_entered"
        else:
            usable_inventory = estimated_stock if estimated_stock is not None else 0
            inventory_source = estimated_stock_source

        salvage_value = float(override.get("salvage_value", 0.0) or 0.0)
        predicted = float(forecast_row["predicted_demand"])
        lower = float(forecast_row["lower_bound"])
        upper = float(forecast_row["upper_bound"])
        residuals = residuals_by_product.get(product_name, [])

        common: dict[str, Any] = {
            "production_date": target_date.date().isoformat(),
            "product_name": product_name,
            "predicted_demand": round(predicted, 1),
            "lower_bound": round(lower, 1),
            "upper_bound": round(upper, 1),
            "selling_price": round(selling_price, 2) if selling_price is not None else None,
            "production_cost": round(production_cost, 2) if production_cost is not None else None,
            "salvage_value": round(salvage_value, 2),
            "usable_inventory": usable_inventory,
            "inventory_source": inventory_source,
            "inventory_needs_confirmation": inventory_source != "operator_entered",
            "training_observations": int(forecast_row["training_observations"]),
        }

        if selling_price is None or production_cost is None:
            products.append({
                **common,
                "unit_underage_cost": None,
                "unit_overage_cost": None,
                "critical_ratio": None,
                "target_stock": None,
                "recommended_units": None,
                "uncertainty_source": "not_available",
                "status": "needs_cost_data",
                "explanation": "Add selling price and production cost to the sales CSV before this product can be optimised.",
            })
            continue

        if selling_price <= production_cost:
            products.append({
                **common,
                "unit_underage_cost": round(selling_price - production_cost, 2),
                "unit_overage_cost": None,
                "critical_ratio": None,
                "target_stock": None,
                "recommended_units": None,
                "uncertainty_source": "not_available",
                "status": "check_unit_economics",
                "explanation": "Selling price must exceed production cost for this basic production-profit optimisation to apply.",
            })
            continue

        if salvage_value > production_cost:
            products.append({
                **common,
                "unit_underage_cost": round(selling_price - production_cost, 2),
                "unit_overage_cost": round(production_cost - salvage_value, 2),
                "critical_ratio": None,
                "target_stock": None,
                "recommended_units": None,
                "uncertainty_source": "not_available",
                "status": "check_salvage_value",
                "explanation": "Salvage value cannot exceed production cost in this model. Check the markdown or recovery value.",
            })
            continue

        underage_cost = selling_price - production_cost
        overage_cost = production_cost - salvage_value
        # If all production cost is recovered on surplus, overage cost is zero.
        critical_ratio = (
            0.999 if overage_cost <= 0
            else underage_cost / (underage_cost + overage_cost)
        )
        target_stock, uncertainty_source = _demand_quantile(
            predicted,
            lower,
            upper,
            residuals,
            global_residuals,
            critical_ratio,
        )
        recommended_units = max(0, target_stock - usable_inventory)
        inventory_note = (
            "The inventory quantity was entered by the operator."
            if inventory_source == "operator_entered"
            else "Inventory is only an estimate from the latest sales record; count physical stock before accepting this plan."
        )
        explanation = (
            f"Target stock is {target_stock} units at a {critical_ratio:.0%} demand quantile. "
            f"The model estimates {predicted:.1f} units of demand; usable inventory is {usable_inventory}. "
            f"Prepare {recommended_units} additional units. {inventory_note}"
        )
        products.append({
            **common,
            "unit_underage_cost": round(underage_cost, 2),
            "unit_overage_cost": round(overage_cost, 2),
            "critical_ratio": round(critical_ratio, 4),
            "target_stock": target_stock,
            "recommended_units": recommended_units,
            "uncertainty_source": uncertainty_source,
            "status": "ready" if inventory_source == "operator_entered" else "verify_inventory",
            "explanation": explanation,
        })

    plannable = [row for row in products if row["recommended_units"] is not None]
    return {
        "model": MODEL_NAME,
        "generated_at": pd.Timestamp.utcnow().isoformat(),
        "production_date": target_date.date().isoformat(),
        "last_observed_date": latest_sales_date.date().isoformat(),
        "data_source": "provided_sales_frame",
        "total_recommended_units": int(sum(row["recommended_units"] for row in plannable)),
        "plannable_products": len(plannable),
        "total_products": len(products),
        "inventory_confirmation_required": any(row["inventory_needs_confirmation"] for row in plannable),
        "products": products,
        "methodology": {
            "underage_cost": "selling_price - production_cost (lost contribution margin)",
            "overage_cost": "production_cost - salvage_value",
            "critical_ratio": "underage_cost / (underage_cost + overage_cost)",
            "demand_quantile": "Empirical chronological backtest residuals; normal approximation from forecast interval when residual history is insufficient.",
        },
        "disclaimer": "Prototype decision support. Verify physical inventory, prices, costs and production constraints before acting on recommendations.",
    }
