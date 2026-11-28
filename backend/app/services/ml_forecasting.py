"""Leakage-aware pooled gradient-boosting forecasts and model selection.

The existing seasonal weekday-median remains the fallback. A pooled
HistGradientBoostingRegressor is selected only when chronological holdout MAE
beats the seasonal model by a configurable minimum margin.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date
from hashlib import sha256
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from backend.app.services.data_pipeline import normalize_sales_frame
from backend.app.services.dates import first_forecast_date
from backend.app.services.forecasting import chronological_backtest, predict_one

ML_MODEL_NAME = "hist_gradient_boosting"
SEASONAL_MODEL_NAME = "seasonal_weekday_median"
MIN_HISTORY_DAYS = 28
MIN_TRAINING_ROWS = 160
MIN_TRAINING_DATES = 42
MIN_TEST_OBSERVATIONS = 30
MIN_MAE_IMPROVEMENT = 0.02

BASE_FEATURES = [
    "day_of_week_sin",
    "day_of_week_cos",
    "day_of_year_sin",
    "day_of_year_cos",
    "is_weekend",
    "trend_days",
    "lag_1",
    "lag_7",
    "lag_14",
    "lag_28",
    "rolling_mean_7d",
    "rolling_mean_28d",
    "rolling_median_28d",
    "rolling_std_28d",
    "same_weekday_median_8w",
    "price_median_28d",
    "days_since_last_observation",
]

# Small process-local cache avoids re-fitting the same rolling backtest for the
# forecast, production, surplus and performance endpoints during page loads.
_COMPARISON_CACHE: dict[tuple[str, int], dict[str, Any]] = {}


def _metrics(actual: list[float], predicted: list[float]) -> dict[str, Any]:
    if not actual:
        return {"mae": None, "wape": None, "observations": 0, "bias": None, "rmse": None}
    actual_array = np.asarray(actual, dtype=float)
    predicted_array = np.asarray(predicted, dtype=float)
    errors = predicted_array - actual_array
    denominator = float(np.abs(actual_array).sum())
    return {
        "mae": round(float(np.abs(errors).mean()), 3),
        "wape": round(float(np.abs(errors).sum() / denominator), 4) if denominator else None,
        "observations": int(len(actual_array)),
        "bias": round(float(errors.mean()), 3),
        "rmse": round(float(np.sqrt(np.mean(np.square(errors)))), 3),
    }


def _feature_columns(products: list[str]) -> list[str]:
    return BASE_FEATURES + [f"product_{index}" for index in range(len(products))]


def _build_feature_row(
    product_history: pd.DataFrame,
    product_name: str,
    target_date: pd.Timestamp,
    product_index: dict[str, int],
    global_start: pd.Timestamp,
) -> dict[str, float]:
    """Build features using rows strictly before target_date."""
    target_date = pd.Timestamp(target_date).normalize()
    history = product_history[product_history["date"] < target_date].sort_values("date")
    usable = history[~history["stockout_flag"].fillna(False)].copy()

    # Only unconstrained sales are used as demand signals. Stockout days become
    # missing observations instead of being treated as true demand.
    units_by_date = {
        pd.Timestamp(row.date).normalize(): float(row.units_sold)
        for row in usable.itertuples(index=False)
    }

    def exact_lag(days: int) -> float:
        value = units_by_date.get(target_date - pd.Timedelta(days, unit="D"))
        return float(value) if value is not None else np.nan

    def trailing_values(days: int) -> list[float]:
        start = target_date - pd.Timedelta(days, unit="D")
        return [value for day, value in units_by_date.items() if start <= day < target_date]

    recent_7 = trailing_values(7)
    recent_28 = trailing_values(28)
    same_weekday_start = target_date - pd.Timedelta(56, unit="D")
    same_weekday_values = [
        value
        for day, value in units_by_date.items()
        if same_weekday_start <= day < target_date and day.dayofweek == target_date.dayofweek
    ]

    recent_prices = pd.to_numeric(
        history.loc[history["date"] >= target_date - pd.Timedelta(28, unit="D"), "selling_price"],
        errors="coerce",
    ).dropna()
    all_prices = pd.to_numeric(history["selling_price"], errors="coerce").dropna()
    price_values = recent_prices if not recent_prices.empty else all_prices

    last_observation_date = max(units_by_date) if units_by_date else None
    day_of_week_angle = 2.0 * np.pi * target_date.dayofweek / 7.0
    day_of_year_angle = 2.0 * np.pi * (target_date.dayofyear - 1) / 365.25

    features: dict[str, float] = {
        "day_of_week_sin": float(np.sin(day_of_week_angle)),
        "day_of_week_cos": float(np.cos(day_of_week_angle)),
        "day_of_year_sin": float(np.sin(day_of_year_angle)),
        "day_of_year_cos": float(np.cos(day_of_year_angle)),
        "is_weekend": float(target_date.dayofweek >= 5),
        "trend_days": float((target_date - global_start).days),
        "lag_1": exact_lag(1),
        "lag_7": exact_lag(7),
        "lag_14": exact_lag(14),
        "lag_28": exact_lag(28),
        "rolling_mean_7d": float(np.mean(recent_7)) if recent_7 else np.nan,
        "rolling_mean_28d": float(np.mean(recent_28)) if recent_28 else np.nan,
        "rolling_median_28d": float(np.median(recent_28)) if recent_28 else np.nan,
        "rolling_std_28d": float(np.std(recent_28, ddof=1)) if len(recent_28) >= 2 else np.nan,
        "same_weekday_median_8w": (
            float(np.median(same_weekday_values)) if same_weekday_values else np.nan
        ),
        "price_median_28d": float(price_values.median()) if not price_values.empty else np.nan,
        "days_since_last_observation": (
            float((target_date - last_observation_date).days)
            if last_observation_date is not None
            else float(MIN_HISTORY_DAYS + 1)
        ),
    }
    product_number = product_index[product_name]
    for index in range(len(product_index)):
        features[f"product_{index}"] = 1.0 if index == product_number else 0.0
    return features


def _build_supervised_frame(canonical: pd.DataFrame) -> tuple[pd.DataFrame, list[str], list[str]]:
    products = sorted(canonical["product_name"].astype(str).unique().tolist())
    product_index = {name: index for index, name in enumerate(products)}
    columns = _feature_columns(products)
    global_start = pd.Timestamp(canonical["date"].min()).normalize()
    samples: list[dict[str, Any]] = []

    for product_name, product_rows in canonical.groupby("product_name", sort=False):
        product_rows = product_rows.sort_values("date")
        product_start = pd.Timestamp(product_rows["date"].min()).normalize()
        for observed in product_rows.itertuples(index=False):
            target_date = pd.Timestamp(observed.date).normalize()
            if bool(observed.stockout_flag):
                continue
            if (target_date - product_start).days < MIN_HISTORY_DAYS:
                continue
            feature_values = _build_feature_row(
                product_rows,
                str(product_name),
                target_date,
                product_index,
                global_start,
            )
            sample: dict[str, Any] = {
                "date": target_date,
                "product_name": str(product_name),
                "actual": float(observed.units_sold),
            }
            sample.update(feature_values)
            samples.append(sample)

    if not samples:
        return pd.DataFrame(columns=["date", "product_name", "actual", *columns]), columns, products
    frame = pd.DataFrame(samples)
    frame[columns] = frame[columns].replace([np.inf, -np.inf], np.nan)
    return frame.sort_values(["date", "product_name"]).reset_index(drop=True), columns, products


def _new_model() -> HistGradientBoostingRegressor:
    # Conservative capacity is intentional: the prototype has hundreds, not
    # millions, of supervised rows. Absolute-error loss is robust to outliers.
    return HistGradientBoostingRegressor(
        loss="absolute_error",
        learning_rate=0.05,
        max_iter=55,
        max_leaf_nodes=7,
        max_depth=3,
        min_samples_leaf=10,
        l2_regularization=2.0,
        max_bins=63,
        early_stopping=False,
        random_state=42,
    )


def _fit_model(training: pd.DataFrame, feature_columns: list[str]) -> HistGradientBoostingRegressor:
    if len(training) < MIN_TRAINING_ROWS:
        raise ValueError(f"Need at least {MIN_TRAINING_ROWS} supervised rows to train the ML model.")
    distinct_dates = int(training["date"].nunique())
    distinct_products = int(training["product_name"].nunique())
    if distinct_dates < MIN_TRAINING_DATES or distinct_products < 2:
        raise ValueError(
            f"Need at least {MIN_TRAINING_DATES} training dates and two products; "
            f"received {distinct_dates} dates across {distinct_products} products."
        )
    model = _new_model()
    model.fit(training[feature_columns], training["actual"].astype(float))
    return model


def _cache_key(canonical: pd.DataFrame, test_days: int) -> tuple[str, int]:
    relevant = canonical[
        ["date", "product_name", "units_sold", "selling_price", "stockout_flag"]
    ].copy()
    hashed = pd.util.hash_pandas_object(relevant, index=False).values.tobytes()
    return sha256(hashed).hexdigest(), int(test_days)


def compare_forecast_models(sales: pd.DataFrame, test_days: int = 28) -> dict[str, Any]:
    """Compare seasonal and pooled gradient boosting using rolling-origin tests.

    Each test date is predicted by a model trained only on earlier feature rows.
    The ML model is selected only if it has enough holdout observations and
    beats the seasonal baseline MAE by at least 2%; otherwise the seasonal
    baseline remains in production.
    """
    if not 7 <= int(test_days) <= 90:
        raise ValueError("test_days must be between 7 and 90.")
    canonical = normalize_sales_frame(sales)
    key = _cache_key(canonical, int(test_days))
    cached = _COMPARISON_CACHE.get(key)
    if cached is not None:
        return deepcopy(cached)

    baseline = chronological_backtest(canonical, test_days=int(test_days))
    supervised, feature_columns, products = _build_supervised_frame(canonical)
    baseline_map = {
        (row["date"], row["product_name"]): row
        for row in baseline["predictions"]
    }
    rows_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    gradient_errors: list[float] = []
    baseline_errors: list[float] = []
    training_rows_used: list[int] = []
    training_dates_used: list[int] = []

    if not supervised.empty:
        all_test_dates = sorted(pd.Timestamp(value) for value in canonical["date"].unique())
        all_test_dates = all_test_dates[-int(baseline["test_days"]):]
        # Fit at weekly rolling origins across the whole holdout window. This
        # keeps local API responses responsive while every sampled prediction
        # remains strictly past-only and both models see identical test dates.
        test_dates = all_test_dates[::4]
        if all_test_dates and test_dates[-1] != all_test_dates[-1]:
            test_dates.append(all_test_dates[-1])
        for test_date in test_dates:
            date_text = test_date.date().isoformat()
            training = supervised[supervised["date"] < test_date]
            testing = supervised[supervised["date"] == test_date]
            if testing.empty:
                continue
            try:
                model = _fit_model(training, feature_columns)
            except ValueError:
                continue
            predictions = np.maximum(0.0, model.predict(testing[feature_columns]))
            training_rows_used.append(int(len(training)))
            training_dates_used.append(int(training["date"].nunique()))
            for (_, observed), predicted in zip(testing.iterrows(), predictions):
                key_tuple = (date_text, str(observed["product_name"]))
                baseline_row = baseline_map.get(key_tuple)
                if baseline_row is None:
                    continue
                actual = float(observed["actual"])
                baseline_prediction = float(baseline_row["predicted"])
                ml_prediction = float(predicted)
                rows_by_key[key_tuple] = {
                    "date": date_text,
                    "product_name": str(observed["product_name"]),
                    "actual": int(round(actual)),
                    "seasonal_prediction": round(baseline_prediction, 2),
                    "last_week_prediction": (
                        round(float(baseline_row["last_week_prediction"]), 2)
                        if baseline_row.get("last_week_prediction") is not None
                        else None
                    ),
                    "gradient_boosting_prediction": round(ml_prediction, 2),
                    "gradient_boosting_error": round(actual - ml_prediction, 3),
                }
                baseline_errors.append(baseline_prediction - actual)
                gradient_errors.append(ml_prediction - actual)

    common_rows = sorted(rows_by_key.values(), key=lambda item: (item["date"], item["product_name"]))
    actual_values = [float(row["actual"]) for row in common_rows]
    seasonal_values = [float(row["seasonal_prediction"]) for row in common_rows]
    gradient_values = [float(row["gradient_boosting_prediction"]) for row in common_rows]
    seasonal_metrics = _metrics(actual_values, seasonal_values)
    if not common_rows:
        # Preserve a meaningful seasonal result even when the ML model cannot
        # form any comparable folds (for example, a newly added product set).
        seasonal_metrics = baseline["metrics"]["seasonal_weekday_median"] | {"rmse": None}
    gradient_metrics = _metrics(actual_values, gradient_values)
    last_week_rows = [row for row in common_rows if row["last_week_prediction"] is not None]
    last_week_metrics = _metrics(
        [float(row["actual"]) for row in last_week_rows],
        [float(row["last_week_prediction"]) for row in last_week_rows],
    )
    baseline_mae = seasonal_metrics["mae"]
    gradient_mae = gradient_metrics["mae"]
    improvement = None
    if baseline_mae not in (None, 0) and gradient_mae is not None:
        improvement = round((baseline_mae - gradient_mae) / baseline_mae, 4)

    enough_holdout = len(common_rows) >= MIN_TEST_OBSERVATIONS
    ml_selected = (
        enough_holdout
        and improvement is not None
        and improvement >= MIN_MAE_IMPROVEMENT
    )
    if ml_selected:
        selected_model = ML_MODEL_NAME
        reason = (
            f"Gradient boosting reduced chronological holdout MAE by {improvement:.1%}, "
            f"meeting the {MIN_MAE_IMPROVEMENT:.0%} selection threshold."
        )
    elif not enough_holdout:
        selected_model = SEASONAL_MODEL_NAME
        reason = (
            f"Seasonal weekday median retained: only {len(common_rows)} comparable ML holdout "
            f"observations were available; at least {MIN_TEST_OBSERVATIONS} are required."
        )
    elif improvement is None:
        selected_model = SEASONAL_MODEL_NAME
        reason = "Seasonal weekday median retained because the ML model could not be evaluated reliably."
    else:
        selected_model = SEASONAL_MODEL_NAME
        reason = (
            f"Seasonal weekday median retained: gradient boosting did not beat its MAE by "
            f"the required {MIN_MAE_IMPROVEMENT:.0%} (observed improvement: {improvement:.1%})."
        )

    selected_values = gradient_values if selected_model == ML_MODEL_NAME else seasonal_values
    per_product: list[dict[str, Any]] = []
    per_frame = pd.DataFrame(common_rows)
    if not per_frame.empty:
        for product_name, group in per_frame.groupby("product_name"):
            actuals = group["actual"].astype(float).tolist()
            predictions = group[
                "gradient_boosting_prediction" if selected_model == ML_MODEL_NAME else "seasonal_prediction"
            ].astype(float).tolist()
            per_product.append({"product_name": str(product_name), **_metrics(actuals, predictions)})

    result = {
        "selected_model": selected_model,
        "selection_reason": reason,
        "minimum_mae_improvement_required": MIN_MAE_IMPROVEMENT,
        "minimum_test_observations": MIN_TEST_OBSERVATIONS,
        "test_days": int(baseline["test_days"]),
        "sampled_test_dates": int(len(test_dates)),
        "date_from": baseline["date_from"],
        "date_to": baseline["date_to"],
        "observations": int(len(common_rows)),
        "models": {
            SEASONAL_MODEL_NAME: seasonal_metrics,
            ML_MODEL_NAME: gradient_metrics,
            "last_week_same_day": last_week_metrics,
        },
        "mae_improvement_vs_seasonal": improvement,
        "training_summary": {
            "supervised_rows_available": int(len(supervised)),
            "median_training_rows_per_fold": (
                int(np.median(training_rows_used)) if training_rows_used else 0
            ),
            "median_training_dates_per_fold": (
                int(np.median(training_dates_used)) if training_dates_used else 0
            ),
            "minimum_training_rows": MIN_TRAINING_ROWS,
            "minimum_training_dates": MIN_TRAINING_DATES,
        },
        "per_product": per_product,
        "predictions": common_rows,
        "methodology": [
            "Gradient boosting is pooled across products, with one-hot product indicators and calendar, lag, rolling-sales and price features.",
            "Four-day-spaced rolling-origin dates are sampled across the requested holdout window; each sampled date is scored by a separately fitted expanding-window model trained only on earlier dates.",
            "Rows marked as stockouts are excluded as training targets and their censored sales are not used as demand-history features.",
            f"The ML model is selected only when it has at least {MIN_TEST_OBSERVATIONS} comparable holdout observations and reduces MAE by at least {MIN_MAE_IMPROVEMENT:.0%} versus the seasonal model.",
        ],
        "disclaimer": "Backtest metrics are historical validation results. They do not guarantee future forecast accuracy, and synthetic demo data is not evidence of real bakery performance.",
    }
    if len(_COMPARISON_CACHE) >= 12:
        _COMPARISON_CACHE.clear()
    _COMPARISON_CACHE[key] = deepcopy(result)
    return result


def _forecast_with_gradient_boosting(
    canonical: pd.DataFrame,
    horizon_days: int,
    comparison: dict[str, Any],
    start_date: date | str | None = None,
) -> dict[str, Any]:
    training, feature_columns, products = _build_supervised_frame(canonical)
    model = _fit_model(training, feature_columns)
    product_index = {name: index for index, name in enumerate(products)}
    global_start = pd.Timestamp(canonical["date"].min()).normalize()
    latest_date = pd.Timestamp(canonical["date"].max()).normalize()
    requested_start = (
        pd.Timestamp(start_date).normalize()
        if start_date is not None
        else pd.Timestamp(first_forecast_date())
    )
    forecast_start = max(requested_start, latest_date + pd.Timedelta(days=1))
    extended = canonical.copy()
    residual_frame = pd.DataFrame(comparison["predictions"])
    global_residuals = (
        residual_frame["actual"].astype(float)
        - residual_frame["gradient_boosting_prediction"].astype(float)
        if not residual_frame.empty
        else pd.Series(dtype=float)
    )
    global_q10 = float(global_residuals.quantile(0.10)) if len(global_residuals) >= 5 else -3.0
    global_q90 = float(global_residuals.quantile(0.90)) if len(global_residuals) >= 5 else 3.0
    product_training_counts = training.groupby("product_name").size().to_dict()
    forecasts: list[dict[str, Any]] = []

    for offset in range(1, horizon_days + 1):
        target_date = forecast_start + pd.Timedelta(offset - 1, unit="D")
        feature_rows: list[dict[str, float]] = []
        price_by_product: dict[str, float | None] = {}
        cost_by_product: dict[str, float | None] = {}
        for product_name in products:
            product_history = extended[extended["product_name"] == product_name]
            feature_rows.append(
                _build_feature_row(product_history, product_name, target_date, product_index, global_start)
            )
            recent = product_history[product_history["date"] >= target_date - pd.Timedelta(28, unit="D")]
            prices = pd.to_numeric(recent["selling_price"], errors="coerce").dropna()
            costs = pd.to_numeric(recent["production_cost"], errors="coerce").dropna()
            price_by_product[product_name] = float(prices.median()) if not prices.empty else None
            cost_by_product[product_name] = float(costs.median()) if not costs.empty else None

        x_future = pd.DataFrame(feature_rows, columns=feature_columns).replace([np.inf, -np.inf], np.nan)
        predictions = np.maximum(0.0, model.predict(x_future))
        new_history_rows: list[dict[str, Any]] = []
        for product_name, prediction in zip(products, predictions):
            product_errors = pd.Series(dtype=float)
            if not residual_frame.empty:
                product_rows = residual_frame[residual_frame["product_name"] == product_name]
                if len(product_rows) >= 5:
                    product_errors = (
                        product_rows["actual"].astype(float)
                        - product_rows["gradient_boosting_prediction"].astype(float)
                    )
            q10 = float(product_errors.quantile(0.10)) if len(product_errors) >= 5 else global_q10
            q90 = float(product_errors.quantile(0.90)) if len(product_errors) >= 5 else global_q90
            lower = max(0.0, float(prediction) + q10)
            upper = max(lower, float(prediction) + q90)
            forecasts.append(
                {
                    "date": target_date.date().isoformat(),
                    "product_name": product_name,
                    "predicted_demand": round(float(prediction), 1),
                    "lower_bound": round(lower, 1),
                    "upper_bound": round(upper, 1),
                    "method": ML_MODEL_NAME,
                    "training_observations": int(product_training_counts.get(product_name, 0)),
                }
            )
            new_history_rows.append(
                {
                    "date": target_date,
                    "product_name": product_name,
                    "units_sold": float(prediction),
                    "selling_price": price_by_product[product_name],
                    "production_cost": cost_by_product[product_name],
                    "promotion": False,
                    "units_produced": np.nan,
                    "opening_stock": np.nan,
                    "discarded_units": np.nan,
                    "stockout_flag": False,
                }
            )
        # Recursive multi-step forecast: predictions from earlier horizon days
        # become lag features, never actual future observations.
        extended = pd.concat([extended, pd.DataFrame(new_history_rows)], ignore_index=True)

    return {
        "model": ML_MODEL_NAME,
        "generated_at": pd.Timestamp.utcnow().isoformat(),
        "last_observed_date": latest_date.date().isoformat(),
        "forecast_start_date": forecast_start.date().isoformat(),
        "horizon_days": int(horizon_days),
        "forecasts": forecasts,
        "backtest_summary": comparison["models"],
        "model_selection": {
            "selected_model": comparison["selected_model"],
            "selection_reason": comparison["selection_reason"],
            "mae_improvement_vs_seasonal": comparison["mae_improvement_vs_seasonal"],
            "comparison_observations": comparison["observations"],
        },
        "interval_note": "Prediction ranges use residual quantiles from chronological gradient-boosting backtests. They are approximate, not calibrated guarantees.",
    }


def forecast_next_days_with_selection(
    sales: pd.DataFrame,
    horizon_days: int = 7,
    *,
    start_date: date | str | None = None,
) -> dict[str, Any]:
    if not 1 <= int(horizon_days) <= 14:
        raise ValueError("horizon_days must be between 1 and 14.")
    canonical = normalize_sales_frame(sales)
    test_days = min(28, max(7, len(canonical["date"].unique()) // 4))
    comparison = compare_forecast_models(canonical, test_days=test_days)

    if comparison["selected_model"] != ML_MODEL_NAME:
        from backend.app.services.forecasting import forecast_next_days_seasonal

        result = forecast_next_days_seasonal(
            canonical, horizon_days=horizon_days, start_date=start_date
        )
        result["model_selection"] = {
            "selected_model": comparison["selected_model"],
            "selection_reason": comparison["selection_reason"],
            "mae_improvement_vs_seasonal": comparison["mae_improvement_vs_seasonal"],
            "comparison_observations": comparison["observations"],
        }
        result["model_comparison"] = comparison["models"]
        return result

    try:
        return _forecast_with_gradient_boosting(
            canonical, horizon_days, comparison, start_date=start_date
        )
    except (ValueError, RuntimeError):
        # Fail safely to the established baseline if final training is not viable.
        from backend.app.services.forecasting import forecast_next_days_seasonal

        result = forecast_next_days_seasonal(
            canonical, horizon_days=horizon_days, start_date=start_date
        )
        result["model_selection"] = {
            "selected_model": SEASONAL_MODEL_NAME,
            "selection_reason": "The ML model passed backtesting but could not be fitted for the final forecast; seasonal baseline used instead.",
            "mae_improvement_vs_seasonal": comparison["mae_improvement_vs_seasonal"],
            "comparison_observations": comparison["observations"],
        }
        result["model_comparison"] = comparison["models"]
        return result
