import pandas as pd
import pytest

from backend.app.services.data_pipeline import normalize_sales_frame
from backend.app.services.ml_forecasting import (
    ML_MODEL_NAME,
    SEASONAL_MODEL_NAME,
    _build_feature_row,
    _build_supervised_frame,
    compare_forecast_models,
    forecast_next_days_with_selection,
)
from backend.scripts.generate_synthetic_data import generate_sales


def demo_sales(days: int = 120, seed: int = 42):
    return generate_sales(days=days, seed=seed, end_date=pd.Timestamp("2026-11-20").date())


def test_model_comparison_reports_both_models_and_uses_validation_rule():
    sales = demo_sales()
    result = compare_forecast_models(sales, test_days=28)

    assert result["selected_model"] in {SEASONAL_MODEL_NAME, ML_MODEL_NAME}
    assert result["models"][SEASONAL_MODEL_NAME]["observations"] == result["observations"]
    assert result["models"][ML_MODEL_NAME]["observations"] == result["observations"]
    assert result["sampled_test_dates"] >= 3
    assert result["minimum_test_observations"] == 30
    assert result["training_summary"]["supervised_rows_available"] > 0
    assert result["selection_reason"]

    if result["selected_model"] == ML_MODEL_NAME:
        assert result["mae_improvement_vs_seasonal"] >= result["minimum_mae_improvement_required"]
    else:
        assert result["mae_improvement_vs_seasonal"] is None or result["mae_improvement_vs_seasonal"] < result["minimum_mae_improvement_required"]


def test_features_do_not_use_target_day_sales():
    sales = normalize_sales_frame(demo_sales())
    product = "Butter Croissant"
    product_rows = sales[sales["product_name"] == product].copy()
    target_date = pd.Timestamp("2026-11-15")
    product_index = {name: index for index, name in enumerate(sorted(sales["product_name"].unique()))}
    global_start = pd.Timestamp(sales["date"].min())

    before = _build_feature_row(product_rows, product, target_date, product_index, global_start)
    target_mask = product_rows["date"] == target_date
    product_rows.loc[target_mask, "units_sold"] = 99999
    after = _build_feature_row(product_rows, product, target_date, product_index, global_start)

    for key in before:
        left, right = before[key], after[key]
        if pd.isna(left):
            assert pd.isna(right)
        else:
            assert left == right


def test_stockout_rows_are_not_supervised_training_targets():
    sales = normalize_sales_frame(demo_sales())
    product = "Butter Croissant"
    target_date = pd.Timestamp("2026-11-10")
    sales.loc[(sales["product_name"] == product) & (sales["date"] == target_date), "stockout_flag"] = True

    supervised, _columns, _products = _build_supervised_frame(sales)
    matches = supervised[
        (supervised["product_name"] == product)
        & (supervised["date"] == target_date)
    ]
    assert matches.empty


def test_ml_forecast_has_valid_horizon_nonnegative_bounds_and_selection_metadata():
    sales = demo_sales()
    result = forecast_next_days_with_selection(sales, horizon_days=7)

    assert result["horizon_days"] == 7
    assert len(result["forecasts"]) == 7 * sales["product_name"].nunique()
    assert result["model"] in {ML_MODEL_NAME, SEASONAL_MODEL_NAME}
    assert result["model_selection"]["selected_model"] == result["model"]
    assert result["model_selection"]["selection_reason"]
    for row in result["forecasts"]:
        assert row["predicted_demand"] >= 0
        assert row["lower_bound"] >= 0
        assert row["upper_bound"] >= row["lower_bound"]


def test_short_history_safely_falls_back_to_seasonal_model():
    sales = demo_sales(days=45, seed=12)
    result = forecast_next_days_with_selection(sales, horizon_days=3)

    assert result["model"] == SEASONAL_MODEL_NAME
    assert result["model_selection"]["selected_model"] == SEASONAL_MODEL_NAME
    assert len(result["forecasts"]) == 3 * sales["product_name"].nunique()


def test_model_comparison_api_endpoint(monkeypatch):
    from fastapi.testclient import TestClient
    import backend.app.main as main_module

    monkeypatch.setattr(main_module, "load_sales_frame", lambda: (demo_sales(), "test_fixture"))
    client = TestClient(main_module.app)
    response = client.get("/api/forecast/backtest?test_days=28")

    assert response.status_code == 200
    payload = response.json()
    assert payload["data_source"] == "test_fixture"
    assert payload["model_comparison"]["selected_model"] in {ML_MODEL_NAME, SEASONAL_MODEL_NAME}
    assert "gradient_boosting" in payload["metrics"]
    assert "selected_model_metrics" in payload["metrics"]
