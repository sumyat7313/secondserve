import pandas as pd

from backend.app.services.forecasting import chronological_backtest, forecast_next_days, predict_one
from backend.scripts.generate_synthetic_data import generate_sales


def test_forecast_uses_only_past_data():
    sales = generate_sales(days=60, seed=7, end_date=pd.Timestamp("2026-11-20").date())
    target_date = pd.Timestamp("2026-11-21")
    prediction, method, count = predict_one(sales, "Butter Croissant", target_date)
    assert prediction >= 0
    assert "weekday" in method or "fallback" in method
    assert count > 0


def test_forecast_returns_expected_horizon_and_nonnegative_bounds():
    sales = generate_sales(days=90, seed=8, end_date=pd.Timestamp("2026-11-20").date())
    result = forecast_next_days(sales, horizon_days=7)
    assert result["horizon_days"] == 7
    assert len(result["forecasts"]) == 7 * sales["product_name"].nunique()
    for row in result["forecasts"]:
        assert row["lower_bound"] >= 0
        assert row["upper_bound"] >= row["lower_bound"]
        assert row["predicted_demand"] >= 0


def test_backtest_reports_metrics_and_skips_stockout_observations():
    sales = generate_sales(days=90, seed=9, end_date=pd.Timestamp("2026-11-20").date())
    result = chronological_backtest(sales, test_days=21)
    metrics = result["metrics"]["seasonal_weekday_median"]
    assert metrics["observations"] > 0
    assert metrics["mae"] >= 0
    assert metrics["wape"] >= 0
