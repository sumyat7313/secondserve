"""Historical performance and impact reporting for SecondServe.

This module deliberately separates three evidence types:
1. Rolling-origin forecast backtest metrics (historical model evaluation).
2. A historical-replay production policy simulation (not actual measured savings).
3. Operator-recorded disposal and surplus-rescue outcomes from source data/logs.

All historical predictions and residual calibration use information strictly
before the date being evaluated to avoid look-ahead leakage.
"""
from __future__ import annotations

from math import ceil
from typing import Any

import numpy as np
import pandas as pd

from backend.app.services.data_pipeline import normalize_sales_frame
from backend.app.services.forecasting import chronological_backtest, predict_one
from backend.app.services.ml_forecasting import compare_forecast_models

BASELINE_NAME = "last_week_same_day"
POLICY_NAME = "newsvendor_residual_quantile"
RESIDUAL_LOOKBACK_DAYS = 56
MIN_RESIDUALS = 5


def _median_before(rows: pd.DataFrame, column: str) -> float | None:
    if rows.empty or column not in rows:
        return None
    values = pd.to_numeric(rows[column], errors="coerce").dropna()
    return float(values.median()) if not values.empty else None


def _build_historical_residuals(sales: pd.DataFrame) -> dict[str, list[tuple[pd.Timestamp, float]]]:
    """Precompute one-step residuals once; each residual is past-only by design."""
    result: dict[str, list[tuple[pd.Timestamp, float]]] = {}
    for product_name, product_rows in sales.groupby("product_name", sort=False):
        product_residuals: list[tuple[pd.Timestamp, float]] = []
        for observation in product_rows.sort_values("date").itertuples(index=False):
            if bool(observation.stockout_flag):
                continue
            observed_date = pd.Timestamp(observation.date)
            prediction, _method, training_count = predict_one(sales, str(product_name), observed_date)
            if training_count > 0:
                product_residuals.append((observed_date, float(observation.units_sold) - float(prediction)))
        result[str(product_name)] = product_residuals
    return result


def _simulate_policy(
    *,
    opening_stock: int,
    actual_demand: int,
    target_stock: int,
    selling_price: float,
    production_cost: float,
    salvage_value: float = 0.0,
) -> dict[str, float | int]:
    """Replay one day's order-up-to decision against realised non-stockout sales."""
    produced_units = max(0, int(target_stock) - int(opening_stock))
    available_units = int(opening_stock) + produced_units
    sold_units = min(int(actual_demand), available_units)
    leftover_units = max(0, available_units - int(actual_demand))
    stockout_units = max(0, int(actual_demand) - available_units)
    underage_cost = max(0.0, float(selling_price) - float(production_cost))
    overage_cost = max(0.0, float(production_cost) - float(salvage_value))
    cost_exposure = leftover_units * overage_cost + stockout_units * underage_cost
    return {
        "production_units": produced_units,
        "leftover_units": leftover_units,
        "stockout_units": stockout_units,
        "cost_exposure": cost_exposure,
        "sold_units": sold_units,
    }


def _aggregate_policy(rows: list[dict[str, float | int]], policy_name: str) -> dict[str, Any]:
    return {
        "name": policy_name,
        "observations": len(rows),
        "simulated_production_units": int(sum(int(row["production_units"]) for row in rows)),
        "simulated_leftover_units": int(sum(int(row["leftover_units"]) for row in rows)),
        "simulated_stockout_units": int(sum(int(row["stockout_units"]) for row in rows)),
        "simulated_cost_exposure": round(sum(float(row["cost_exposure"]) for row in rows), 2),
    }


def _reduction(baseline: float, optimised: float) -> tuple[float | None, float | None]:
    absolute = round(baseline - optimised, 2)
    percentage = round((baseline - optimised) / baseline, 4) if baseline > 0 else None
    return absolute, percentage


def build_performance_analytics(
    sales: pd.DataFrame,
    *,
    test_days: int = 28,
    surplus_events: list[dict[str, Any]] | None = None,
    data_source: str = "local_csv",
) -> dict[str, Any]:
    """Build backtest metrics, production replay and recorded impact indicators."""
    if not 7 <= int(test_days) <= 90:
        raise ValueError("test_days must be between 7 and 90.")

    canonical = normalize_sales_frame(sales)
    backtest = chronological_backtest(canonical, test_days=int(test_days))
    model_comparison = compare_forecast_models(canonical, test_days=int(test_days))
    selected_model = model_comparison["selected_model"]
    selected_prediction_field = (
        "gradient_boosting_prediction"
        if selected_model == "hist_gradient_boosting"
        else "seasonal_prediction"
    )
    selected_prediction_map = {
        (row["date"], row["product_name"]): float(row[selected_prediction_field])
        for row in model_comparison["predictions"]
    }
    selected_residuals: dict[str, list[tuple[pd.Timestamp, float]]] = {}
    for row in model_comparison["predictions"]:
        residual = float(row["actual"]) - float(row[selected_prediction_field])
        selected_residuals.setdefault(str(row["product_name"]), []).append(
            (pd.Timestamp(row["date"]), residual)
        )
    start_date = pd.Timestamp(backtest["date_from"])
    end_date = pd.Timestamp(backtest["date_to"])
    period_rows = canonical[(canonical["date"] >= start_date) & (canonical["date"] <= end_date)].copy()

    # Policy simulation is limited to rows with comparable last-week baselines,
    # product economics, and no observed stockout (sales then proxy demand).
    baseline_policy_rows: list[dict[str, float | int]] = []
    secondserve_policy_rows: list[dict[str, float | int]] = []
    skipped_policy_rows = 0
    imputed_opening_stock_rows = 0

    for detail in backtest["predictions"]:
        # Only replay dates where both candidate forecasts were evaluated on
        # the same sampled rolling-origin holdout.
        if (detail["date"], str(detail["product_name"])) not in selected_prediction_map:
            skipped_policy_rows += 1
            continue
        if detail.get("last_week_prediction") is None:
            skipped_policy_rows += 1
            continue
        target_date = pd.Timestamp(detail["date"])
        product_name = str(detail["product_name"])
        day_match = period_rows[
            (period_rows["date"] == target_date)
            & (period_rows["product_name"] == product_name)
        ]
        if day_match.empty:
            skipped_policy_rows += 1
            continue
        observed = day_match.iloc[0]
        if bool(observed["stockout_flag"]):
            skipped_policy_rows += 1
            continue

        history = canonical[
            (canonical["product_name"] == product_name)
            & (canonical["date"] < target_date)
        ].sort_values("date")
        recent_history = history[history["date"] >= target_date - pd.Timedelta(28, unit="D")]
        selling_price = _median_before(recent_history, "selling_price")
        production_cost = _median_before(recent_history, "production_cost")
        if selling_price is None or production_cost is None or selling_price <= production_cost:
            skipped_policy_rows += 1
            continue

        opening_value = observed["opening_stock"]
        if pd.isna(opening_value):
            opening_stock = 0
            imputed_opening_stock_rows += 1
        else:
            opening_stock = max(0, int(opening_value))

        detail_key = (detail["date"], product_name)
        point_forecast = selected_prediction_map.get(detail_key, float(detail["predicted"]))
        baseline_forecast = float(detail["last_week_prediction"])
        actual_demand = int(observed["units_sold"])
        salvage_value = 0.0
        underage = max(0.0, selling_price - production_cost)
        overage = max(0.0, production_cost - salvage_value)
        critical_ratio = 0.999 if overage <= 0 else underage / (underage + overage)

        residual_floor = target_date - pd.Timedelta(RESIDUAL_LOOKBACK_DAYS, unit="D")
        residuals = [
            value for residual_date, value in selected_residuals.get(product_name, [])
            if residual_floor <= residual_date < target_date
        ]
        if len(residuals) >= MIN_RESIDUALS:
            scenarios = np.maximum(0.0, point_forecast + np.asarray(residuals, dtype=float))
            secondserve_target = max(0, int(ceil(float(np.quantile(scenarios, critical_ratio)))))
        else:
            # Explicit fallback: with insufficient residual history, use the
            # point forecast rather than fabricate a confidence distribution.
            secondserve_target = max(0, int(ceil(point_forecast)))

        baseline_target = max(0, int(ceil(baseline_forecast)))
        baseline_policy_rows.append(
            _simulate_policy(
                opening_stock=opening_stock,
                actual_demand=actual_demand,
                target_stock=baseline_target,
                selling_price=selling_price,
                production_cost=production_cost,
                salvage_value=salvage_value,
            )
        )
        secondserve_policy_rows.append(
            _simulate_policy(
                opening_stock=opening_stock,
                actual_demand=actual_demand,
                target_stock=secondserve_target,
                selling_price=selling_price,
                production_cost=production_cost,
                salvage_value=salvage_value,
            )
        )

    baseline_policy = _aggregate_policy(baseline_policy_rows, "Last-week same-day baseline")
    secondserve_policy = _aggregate_policy(secondserve_policy_rows, "SecondServe optimised target stock")
    leftover_reduction, leftover_reduction_pct = _reduction(
        baseline_policy["simulated_leftover_units"], secondserve_policy["simulated_leftover_units"]
    )
    stockout_change, stockout_change_pct = _reduction(
        baseline_policy["simulated_stockout_units"], secondserve_policy["simulated_stockout_units"]
    )
    cost_reduction, cost_reduction_pct = _reduction(
        baseline_policy["simulated_cost_exposure"], secondserve_policy["simulated_cost_exposure"]
    )

    # These are observed fields supplied in the underlying historical CSV.
    # Count only rows where the field was actually populated.
    discarded = pd.to_numeric(period_rows["discarded_units"], errors="coerce")
    produced = pd.to_numeric(period_rows["units_produced"], errors="coerce")
    sold = pd.to_numeric(period_rows["units_sold"], errors="coerce")
    discarded_complete = int(discarded.notna().sum())
    recorded_discarded_units = int(discarded.fillna(0).sum())
    recorded_units_sold = int(sold.fillna(0).sum())
    recorded_units_produced = int(produced.fillna(0).sum())
    waste_denominator = recorded_discarded_units + recorded_units_sold
    recorded_discard_rate = (
        round(recorded_discarded_units / waste_denominator, 4) if waste_denominator else None
    )

    # Surplus rescue events are operational records, not part of the historical
    # forecast test set. Show all locally recorded event dates separately rather
    # than silently excluding current actions because they occur after test_end.
    event_rows = surplus_events or []
    recovered_actions = {"markdown", "redistribution", "staff_meal"}
    recovered_units = sum(
        int(row.get("outcome_units", 0) or 0)
        for row in event_rows
        if row.get("action_taken") in recovered_actions
    )
    disposed_outcome_units = sum(
        int(row.get("outcome_units", 0) or 0)
        for row in event_rows
        if row.get("action_taken") == "discarded"
    )
    recorded_surplus_units = recovered_units + disposed_outcome_units
    rescue_rate = (
        round(recovered_units / recorded_surplus_units, 4) if recorded_surplus_units else None
    )
    action_breakdown: dict[str, dict[str, int]] = {}
    for row in event_rows:
        action = str(row.get("action_taken", "unknown"))
        bucket = action_breakdown.setdefault(action, {"events": 0, "units": 0})
        bucket["events"] += 1
        bucket["units"] += int(row.get("outcome_units", 0) or 0)

    return {
        "generated_at": pd.Timestamp.utcnow().isoformat(),
        "data_source": data_source,
        "evaluation_period": {
            "test_days": int(backtest["test_days"]),
            "date_from": backtest["date_from"],
            "date_to": backtest["date_to"],
            "products": int(period_rows["product_name"].nunique()),
            "observations": int(model_comparison["models"][selected_model]["observations"]),
        },
        "forecast_performance": {
            "model": selected_model,
            "baseline_model": BASELINE_NAME,
            "model_metrics": model_comparison["models"][selected_model],
            "baseline_metrics": model_comparison["models"]["last_week_same_day"],
            "mae_improvement_vs_baseline": (
                round(
                    (model_comparison["models"]["last_week_same_day"]["mae"] - model_comparison["models"][selected_model]["mae"])
                    / model_comparison["models"]["last_week_same_day"]["mae"],
                    4,
                )
                if model_comparison["models"]["last_week_same_day"]["mae"] not in (None, 0)
                and model_comparison["models"][selected_model]["mae"] is not None
                else None
            ),
            "per_product": model_comparison["per_product"],
            "model_comparison": model_comparison["models"],
            "selection_reason": model_comparison["selection_reason"],
            "mae_improvement_vs_seasonal": model_comparison["mae_improvement_vs_seasonal"],
        },
        "policy_simulation": {
            "label": "Historical replay simulation",
            "baseline": baseline_policy,
            "secondserve": secondserve_policy,
            "comparison": {
                "leftover_units_reduction": leftover_reduction,
                "leftover_units_reduction_pct": leftover_reduction_pct,
                "stockout_units_reduction": stockout_change,
                "stockout_units_reduction_pct": stockout_change_pct,
                "cost_exposure_reduction": cost_reduction,
                "cost_exposure_reduction_pct": cost_reduction_pct,
            },
            "skipped_rows": int(skipped_policy_rows),
            "opening_stock_imputed_zero_rows": int(imputed_opening_stock_rows),
        },
        "observed_operations": {
            "recorded_discarded_units": recorded_discarded_units,
            "recorded_units_sold": recorded_units_sold,
            "recorded_units_produced": recorded_units_produced,
            "recorded_discard_rate": recorded_discard_rate,
            "rows_in_period": int(len(period_rows)),
            "rows_with_discard_data": discarded_complete,
            "discard_data_completeness": round(discarded_complete / len(period_rows), 4) if len(period_rows) else 0.0,
            "evidence_label": "Recorded historical CSV values; completeness depends on the uploaded source data.",
        },
        "surplus_outcomes": {
            "events_recorded": len(event_rows),
            "recorded_recovered_units": int(recovered_units),
            "recorded_discarded_outcome_units": int(disposed_outcome_units),
            "recorded_surplus_units": int(recorded_surplus_units),
            "rescue_rate": rescue_rate,
            "actions": action_breakdown,
            "evidence_label": "Operator-entered outcomes. Rescued units are markdown, redistribution and staff meals. Rescue rate is rescued units divided by rescued plus discarded units. Projections are not treated as measured waste.",
        },
        "methodology": [
            "Forecast metrics are sampled rolling-origin chronological backtests across the selected holdout window; each prediction only uses dates strictly earlier than its test date.",
            "The production-policy replay uses the same sampled holdout dates for both policies so the comparison is like-for-like.",
            "The policy comparison replays two one-day order-up-to policies against non-stockout historical sales: last-week same-day target versus SecondServe's forecast and Newsvendor critical-ratio target.",
            "The policy simulation uses the model selected by chronological validation, historical opening stock when available, trailing median selling price and production cost, zero salvage value, and only earlier selected-model validation residuals where available. Missing opening stock is assumed to be zero and counted.",
            model_comparison["selection_reason"],
            "Simulated leftover and stockout units are modelled outcomes, not measured food waste or actual lost sales. Cost exposure is an indicative proxy, not audited profit or savings.",
            "Recorded discarded units come from the historical CSV. Surplus rescue outcomes come from operator-entered event logs and are self-reported.",
        ],
        "disclaimer": "Prototype analytics. Separate backtested forecasts, simulated policy outcomes and recorded operational data. Do not present simulated reductions as verified real-world impact.",
    }
