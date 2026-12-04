import math

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app.services.forecasting import forecast_next_days
from backend.app.services.surplus import build_surplus_analysis
from backend.scripts.generate_synthetic_data import generate_sales
from backend.app.services.dates import first_forecast_date


def demo_sales():
    return generate_sales(days=120, seed=32, end_date=pd.Timestamp("2026-11-20").date())


def test_surplus_analysis_requires_physical_inventory_for_estimate():
    result = build_surplus_analysis(demo_sales())
    assert result["analysis_date"] == first_forecast_date().isoformat()
    assert result["total_products"] == 8
    assert result["analysed_products"] == 0
    assert result["products_needing_inventory"] == 8
    assert all(row["status"] == "needs_inventory" for row in result["products"])


def test_surplus_projection_prorates_demand_over_remaining_hours():
    sales = demo_sales()
    first = forecast_next_days(sales, horizon_days=1)["forecasts"][0]
    result = build_surplus_analysis(
        sales,
        hours_elapsed=5,
        operating_hours=10,
        inventory_inputs={first["product_name"]: {"current_stock": 30}},
    )
    row = next(item for item in result["products"] if item["product_name"] == first["product_name"])
    expected_remaining = first["predicted_demand"] * 0.5
    assert row["expected_remaining_sales"] == round(expected_remaining, 1)
    assert row["projected_surplus_units"] == max(0, 30 - math.ceil(expected_remaining))


def test_sales_pace_factor_is_bounded():
    sales = demo_sales()
    first = forecast_next_days(sales, horizon_days=1)["forecasts"][0]
    very_high_sales = math.ceil(first["predicted_demand"] * 0.5 * 10)
    result = build_surplus_analysis(
        sales,
        hours_elapsed=5,
        operating_hours=10,
        inventory_inputs={first["product_name"]: {"current_stock": 100, "units_sold_today": very_high_sales}},
    )
    row = next(item for item in result["products"] if item["product_name"] == first["product_name"])
    assert row["pace_factor_applied"] is True
    assert row["pace_factor"] == 1.5


def test_no_remaining_hours_means_all_stock_is_projected_surplus():
    sales = demo_sales()
    first = forecast_next_days(sales, horizon_days=1)["forecasts"][0]
    result = build_surplus_analysis(
        sales,
        hours_elapsed=10,
        operating_hours=10,
        inventory_inputs={first["product_name"]: {"current_stock": 17}},
    )
    row = next(item for item in result["products"] if item["product_name"] == first["product_name"])
    assert row["expected_remaining_sales"] == 0
    assert row["projected_surplus_units"] == 17


def test_stockout_risk_is_not_labelled_as_surplus():
    sales = demo_sales()
    first = forecast_next_days(sales, horizon_days=1)["forecasts"][0]
    result = build_surplus_analysis(
        sales,
        hours_elapsed=5,
        operating_hours=10,
        inventory_inputs={first["product_name"]: {"current_stock": 0}},
    )
    row = next(item for item in result["products"] if item["product_name"] == first["product_name"])
    assert row["status"] == "stockout_risk"
    assert row["projected_surplus_units"] == 0
    assert row["projected_stockout_units"] > 0


def test_rejects_invalid_analysis_date_and_hours():
    sales = demo_sales()
    with pytest.raises(ValueError, match="after the latest"):
        build_surplus_analysis(sales, analysis_date="2026-11-20")
    with pytest.raises(ValueError, match="Hours elapsed"):
        build_surplus_analysis(sales, hours_elapsed=11, operating_hours=10)


def test_surplus_analysis_api_endpoint(monkeypatch):
    import backend.app.main as main_module

    monkeypatch.setattr(main_module, "load_sales_frame", lambda: (demo_sales(), "test_fixture"))
    client = TestClient(main_module.app)
    response = client.post(
        "/api/surplus/analyze",
        json={
            "hours_elapsed": 5,
            "operating_hours": 10,
            "inventory": [{"product_name": "Butter Croissant", "current_stock": 22, "units_sold_today": 20}],
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["data_source"] == "test_fixture"
    assert payload["analysed_products"] == 1
    croissant = next(row for row in payload["products"] if row["product_name"] == "Butter Croissant")
    assert croissant["current_stock"] == 22
    assert croissant["pace_factor_applied"] is True


def test_surplus_event_is_saved_and_returned(monkeypatch, tmp_path):
    import backend.app.main as main_module
    import backend.app.services.storage as storage_module

    event_file = tmp_path / "surplus_events.csv"

    # Keep this test isolated from remote Supabase records.
    monkeypatch.setattr(storage_module, "get_supabase_client", lambda: None)

    # Use a temporary local CSV file for this test.
    monkeypatch.setattr(storage_module, "surplus_events_file_path", lambda: event_file)

    monkeypatch.setattr(
        main_module,
        "save_surplus_event",
        storage_module.save_surplus_event,
    )
    monkeypatch.setattr(
        main_module,
        "load_surplus_events",
        storage_module.load_surplus_events,
    )
    client = TestClient(main_module.app)

    response = client.post(
        "/api/surplus/events",
        json={
            "event_date": "2026-11-21",
            "product_name": "Butter Croissant",
            "projected_surplus_units": 8,
            "action_taken": "markdown",
            "outcome_units": 6,
            "notes": "Markdown offered near closing.",
        },
    )
    assert response.status_code == 200
    assert response.json()["event"]["outcome_units"] == 6

    history = client.get("/api/surplus/events")
    assert history.status_code == 200
    assert len(history.json()["events"]) == 1
    assert history.json()["events"][0]["product_name"] == "Butter Croissant"


def test_surplus_event_accepts_outcome_larger_than_projected_surplus(monkeypatch, tmp_path):
    import backend.app.main as main_module
    import backend.app.services.storage as storage_module

    event_file = tmp_path / "surplus_events.csv"
    monkeypatch.setattr(storage_module, "get_supabase_client", lambda: None)
    monkeypatch.setattr(storage_module, "surplus_events_file_path", lambda: event_file)
    monkeypatch.setattr(main_module, "save_surplus_event", storage_module.save_surplus_event)
    client = TestClient(main_module.app)
    response = client.post(
        "/api/surplus/events",
        json={
            "event_date": "2026-11-21",
            "product_name": "Butter Croissant",
            "projected_surplus_units": 3,
            "action_taken": "redistribution",
            "outcome_units": 4,
        },
    )
    assert response.status_code == 200
    assert response.json()["event"]["outcome_units"] == 4


def test_surplus_event_rejects_units_when_action_is_none():
    import backend.app.main as main_module

    client = TestClient(main_module.app)
    response = client.post(
        "/api/surplus/events",
        json={
            "event_date": "2026-11-21",
            "product_name": "Butter Croissant",
            "projected_surplus_units": 3,
            "action_taken": "none",
            "outcome_units": 1,
        },
    )
    assert response.status_code == 422
