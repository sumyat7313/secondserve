import pandas as pd
import pytest

from backend.app.services.analytics import build_performance_analytics
from backend.scripts.generate_synthetic_data import generate_sales


def demo_sales():
    return generate_sales(days=120, seed=42, end_date=pd.Timestamp("2026-11-20").date())


def test_performance_analytics_separates_backtest_simulation_and_observed_data():
    result = build_performance_analytics(demo_sales(), test_days=28, data_source="test_fixture")

    assert result["data_source"] == "test_fixture"
    assert result["evaluation_period"]["test_days"] == 28
    assert result["evaluation_period"]["products"] == 8
    assert result["forecast_performance"]["model_metrics"]["observations"] > 0
    assert result["forecast_performance"]["baseline_metrics"]["observations"] > 0
    assert result["policy_simulation"]["baseline"]["observations"] > 0
    assert result["policy_simulation"]["secondserve"]["observations"] > 0
    assert result["observed_operations"]["rows_with_discard_data"] > 0
    assert "not measured" in result["disclaimer"].lower() or "verified real-world impact" in result["disclaimer"].lower()


def test_policy_simulation_reports_nonnegative_counts_and_cost_exposure():
    result = build_performance_analytics(demo_sales(), test_days=21)
    for policy_name in ("baseline", "secondserve"):
        policy = result["policy_simulation"][policy_name]
        assert policy["simulated_production_units"] >= 0
        assert policy["simulated_leftover_units"] >= 0
        assert policy["simulated_stockout_units"] >= 0
        assert policy["simulated_cost_exposure"] >= 0


def test_surplus_events_are_summarised_as_operator_recorded_outcomes():
    events = [
        {"event_date": "2026-11-15", "action_taken": "redistribution", "outcome_units": 5},
        {"event_date": "2026-11-16", "action_taken": "markdown", "outcome_units": 3},
        {"event_date": "2026-10-01", "action_taken": "staff_meal", "outcome_units": 2},
        {"event_date": "2026-11-17", "action_taken": "discarded", "outcome_units": 4},
    ]
    result = build_performance_analytics(demo_sales(), test_days=28, surplus_events=events)
    assert result["surplus_outcomes"]["events_recorded"] == 4
    assert result["surplus_outcomes"]["recorded_recovered_units"] == 10
    assert result["surplus_outcomes"]["recorded_discarded_outcome_units"] == 4
    assert result["surplus_outcomes"]["recorded_surplus_units"] == 14
    assert result["surplus_outcomes"]["rescue_rate"] == round(10 / 14, 4)
    assert result["surplus_outcomes"]["actions"]["redistribution"]["events"] == 1


def test_invalid_test_window_is_rejected():
    with pytest.raises(ValueError, match="test_days must be between 7 and 90"):
        build_performance_analytics(demo_sales(), test_days=6)


def test_performance_analytics_api_endpoint(monkeypatch):
    import backend.app.main as main_module

    monkeypatch.setattr(main_module, "load_sales_frame", lambda: (demo_sales(), "test_fixture"))
    monkeypatch.setattr(main_module, "load_surplus_events", lambda limit=500: [])
    from fastapi.testclient import TestClient

    client = TestClient(main_module.app)
    response = client.get("/api/analytics/performance?test_days=28")
    assert response.status_code == 200
    payload = response.json()
    assert payload["data_source"] == "test_fixture"
    assert payload["evaluation_period"]["test_days"] == 28
    assert "policy_simulation" in payload
