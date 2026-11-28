"""Interpretable seasonal baseline forecasting and chronological backtesting."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from backend.app.services.data_pipeline import normalize_sales_frame
from backend.app.services.dates import first_forecast_date


MODEL_NAME = "seasonal_weekday_median"


def _usable_history(sales: pd.DataFrame, product_name: str, target_date: pd.Timestamp) -> pd.DataFrame:
    history = sales[
        (sales["product_name"] == product_name) & (sales["date"] < target_date)
    ].copy()
    if "stockout_flag" in history.columns:
        history = history[~history["stockout_flag"].fillna(False)]
    return history.sort_values("date")


def predict_one(
    sales: pd.DataFrame,
    product_name: str,
    target_date: pd.Timestamp,
    history_weeks: int = 8,
) -> tuple[float, str, int]:
    """Predict a single product/day using only observations before target_date."""
    history = _usable_history(sales, product_name, target_date)
    if history.empty:
        return 0.0, "no_history", 0

    lookback_start = target_date - pd.Timedelta(history_weeks * 7, unit="D")
    weekday_history = history[
        (history["date"] >= lookback_start)
        & (history["date"].dt.dayofweek == target_date.dayofweek)
    ]

    # A median across matching weekdays is robust to a single unusually busy day.
    if len(weekday_history) >= 2:
        return (
            float(weekday_history["units_sold"].median()),
            f"weekday_median_{history_weeks}w",
            int(len(weekday_history)),
        )

    recent_history = history[history["date"] >= target_date - pd.Timedelta(28, unit="D")]
    if len(recent_history) >= 3:
        return float(recent_history["units_sold"].median()), "recent_28d_median_fallback", int(len(recent_history))

    return float(history["units_sold"].median()), "product_history_median_fallback", int(len(history))


def _safe_metrics(actual: list[float], predicted: list[float]) -> dict[str, Any]:
    if not actual:
        return {"mae": None, "wape": None, "observations": 0, "bias": None}
    actual_arr = np.asarray(actual, dtype=float)
    predicted_arr = np.asarray(predicted, dtype=float)
    errors = predicted_arr - actual_arr
    denominator = float(np.abs(actual_arr).sum())
    return {
        "mae": round(float(np.abs(errors).mean()), 3),
        "wape": round(float(np.abs(errors).sum() / denominator), 4) if denominator else None,
        "observations": int(len(actual_arr)),
        "bias": round(float(errors.mean()), 3),
    }


def chronological_backtest(sales: pd.DataFrame, test_days: int = 28) -> dict[str, Any]:
    """Rolling-origin one-day forecasts over the final test_days unique dates.

    Each prediction only sees records with dates strictly earlier than the date
    being predicted. Rows flagged as stockouts are excluded because units_sold
    can understate unconstrained customer demand on those days.
    """
    canonical = normalize_sales_frame(sales)
    unique_dates = sorted(canonical["date"].unique())
    if len(unique_dates) < 15:
        raise ValueError("At least 15 distinct sales dates are needed for backtesting.")

    test_dates = unique_dates[-min(test_days, max(1, len(unique_dates) - 14)):]
    seasonal_actual: list[float] = []
    seasonal_predicted: list[float] = []
    last_week_actual: list[float] = []
    last_week_predicted: list[float] = []
    detail_rows: list[dict[str, Any]] = []

    for test_date_raw in test_dates:
        test_date = pd.Timestamp(test_date_raw)
        day_rows = canonical[canonical["date"] == test_date]
        for observed in day_rows.itertuples(index=False):
            if bool(observed.stockout_flag):
                continue

            prediction, method, training_count = predict_one(
                canonical, str(observed.product_name), test_date
            )
            history = _usable_history(canonical, str(observed.product_name), test_date)
            previous_week = history[history["date"] == test_date - pd.Timedelta(7, unit="D")]
            if not previous_week.empty:
                last_week_prediction = float(previous_week.iloc[-1]["units_sold"])
                last_week_actual.append(float(observed.units_sold))
                last_week_predicted.append(last_week_prediction)
            else:
                last_week_prediction = None

            seasonal_actual.append(float(observed.units_sold))
            seasonal_predicted.append(prediction)
            detail_rows.append(
                {
                    "date": test_date.date().isoformat(),
                    "product_name": str(observed.product_name),
                    "actual": int(observed.units_sold),
                    "predicted": round(prediction, 2),
                    "last_week_prediction": (
                        round(last_week_prediction, 2) if last_week_prediction is not None else None
                    ),
                    "method": method,
                    "training_observations": training_count,
                }
            )

    per_product: list[dict[str, Any]] = []
    detail_frame = pd.DataFrame(detail_rows)
    if not detail_frame.empty:
        for product_name, group in detail_frame.groupby("product_name"):
            metric = _safe_metrics(group["actual"].tolist(), group["predicted"].tolist())
            per_product.append({"product_name": product_name, **metric})

    seasonal_metrics = _safe_metrics(seasonal_actual, seasonal_predicted)
    last_week_metrics = _safe_metrics(last_week_actual, last_week_predicted)
    improvement = None
    if seasonal_metrics["mae"] is not None and last_week_metrics["mae"] not in (None, 0):
        improvement = round(
            (last_week_metrics["mae"] - seasonal_metrics["mae"])
            / last_week_metrics["mae"],
            4,
        )

    return {
        "model": MODEL_NAME,
        "test_days": int(len(test_dates)),
        "date_from": pd.Timestamp(test_dates[0]).date().isoformat(),
        "date_to": pd.Timestamp(test_dates[-1]).date().isoformat(),
        "metrics": {
            "seasonal_weekday_median": seasonal_metrics,
            "last_week_same_day": last_week_metrics,
            "mae_improvement_vs_last_week": improvement,
        },
        "per_product": sorted(per_product, key=lambda item: item["product_name"]),
        "predictions": detail_rows,
    }


def forecast_next_days_seasonal(
    sales: pd.DataFrame,
    horizon_days: int = 7,
    *,
    start_date: date | str | None = None,
) -> dict[str, Any]:
    """Forecast each product with the established seasonal baseline."""
    if not 1 <= horizon_days <= 14:
        raise ValueError("horizon_days must be between 1 and 14.")
    canonical = normalize_sales_frame(sales)
    last_date = pd.Timestamp(canonical["date"].max()).normalize()
    requested_start = (
        pd.Timestamp(start_date).normalize()
        if start_date is not None
        else pd.Timestamp(first_forecast_date())
    )
    # Never forecast on or before a date already present in the sales data.
    forecast_start = max(requested_start, last_date + pd.Timedelta(days=1))
    products = sorted(canonical["product_name"].unique().tolist())

    try:
        test_days = min(28, max(7, len(canonical["date"].unique()) // 4))
        backtest = chronological_backtest(canonical, test_days=test_days)
        error_frame = pd.DataFrame(backtest["predictions"])
    except ValueError:
        backtest = None
        error_frame = pd.DataFrame()

    global_errors = (
        error_frame["actual"].astype(float) - error_frame["predicted"].astype(float)
        if not error_frame.empty
        else pd.Series(dtype=float)
    )
    global_q10 = float(global_errors.quantile(0.10)) if len(global_errors) >= 5 else -3.0
    global_q90 = float(global_errors.quantile(0.90)) if len(global_errors) >= 5 else 3.0

    forecasts: list[dict[str, Any]] = []
    for offset in range(1, horizon_days + 1):
        target_date = forecast_start + pd.Timedelta(offset - 1, unit="D")
        for product_name in products:
            predicted, method, count = predict_one(canonical, product_name, target_date)
            product_errors = pd.Series(dtype=float)
            if not error_frame.empty:
                product_rows = error_frame[error_frame["product_name"] == product_name]
                if len(product_rows) >= 5:
                    product_errors = (
                        product_rows["actual"].astype(float)
                        - product_rows["predicted"].astype(float)
                    )
            q10 = float(product_errors.quantile(0.10)) if len(product_errors) >= 5 else global_q10
            q90 = float(product_errors.quantile(0.90)) if len(product_errors) >= 5 else global_q90
            lower = max(0.0, predicted + q10)
            upper = max(lower, predicted + q90)
            forecasts.append(
                {
                    "date": target_date.date().isoformat(),
                    "product_name": product_name,
                    "predicted_demand": round(max(0.0, predicted), 1),
                    "lower_bound": round(lower, 1),
                    "upper_bound": round(upper, 1),
                    "method": method,
                    "training_observations": count,
                }
            )

    return {
        "model": MODEL_NAME,
        "generated_at": pd.Timestamp.utcnow().isoformat(),
        "last_observed_date": last_date.date().isoformat(),
        "forecast_start_date": forecast_start.date().isoformat(),
        "horizon_days": horizon_days,
        "forecasts": forecasts,
        "backtest_summary": backtest["metrics"] if backtest else None,
        "interval_note": "Intervals are estimated from recent rolling backtest errors; they are approximate, not calibrated guarantees.",
    }


def forecast_next_days(
    sales: pd.DataFrame,
    horizon_days: int = 7,
    *,
    start_date: date | str | None = None,
) -> dict[str, Any]:
    """Forecast using the validated model winner, falling back to seasonal median.

    The import is local to avoid a circular import: the ML module reuses the
    seasonal prediction and backtest functions defined above.
    """
    from backend.app.services.ml_forecasting import forecast_next_days_with_selection

    return forecast_next_days_with_selection(
        sales, horizon_days=horizon_days, start_date=start_date
    )
