import pandas as pd

from backend.app.services.production import build_production_plan
from backend.scripts.generate_synthetic_data import generate_sales
from backend.app.services.dates import first_forecast_date


def _demo_sales():
    return generate_sales(
        days=120,
        seed=21,
        end_date=pd.Timestamp("2026-11-20").date(),
    )


def test_production_plan_returns_products_and_nonnegative_quantities():
    result = build_production_plan(_demo_sales())
    assert result["production_date"] == first_forecast_date().isoformat()
    assert result["total_products"] == 8
    assert result["plannable_products"] == 8
    assert result["total_recommended_units"] >= 0
    for row in result["products"]:
        assert row["target_stock"] >= 0
        assert row["recommended_units"] >= 0
        assert 0 < row["critical_ratio"] < 1


def test_manual_inventory_reduces_recommended_production():
    sales = _demo_sales()
    initial = build_production_plan(sales)
    first = initial["products"][0]
    high_stock = first["target_stock"] + 20
    updated = build_production_plan(
        sales,
        inventory_overrides={first["product_name"]: {"usable_inventory": high_stock}},
    )
    changed = next(row for row in updated["products"] if row["product_name"] == first["product_name"])
    assert changed["inventory_source"] == "operator_entered"
    assert changed["recommended_units"] == 0
    assert changed["status"] == "ready"


def test_critical_ratio_uses_underage_and_overage_costs():
    result = build_production_plan(_demo_sales())
    croissant = next(row for row in result["products"] if row["product_name"] == "Butter Croissant")
    # $3.50 selling price, $1.05 production cost and $0 salvage value.
    expected = (3.50 - 1.05) / ((3.50 - 1.05) + 1.05)
    assert croissant["critical_ratio"] == round(expected, 4)


def test_inventory_estimates_are_flagged_for_confirmation():
    result = build_production_plan(_demo_sales())
    assert result["inventory_confirmation_required"] is True
    assert all(row["inventory_needs_confirmation"] for row in result["products"])
    assert all(row["status"] == "verify_inventory" for row in result["products"])


def test_rejects_production_date_before_last_sales_date():
    import pytest

    with pytest.raises(ValueError, match="after the latest"):
        build_production_plan(_demo_sales(), production_date="2026-11-20")


def test_production_plan_api_endpoint(monkeypatch):
    from fastapi.testclient import TestClient
    import backend.app.main as main_module

    monkeypatch.setattr(main_module, "load_sales_frame", lambda: (_demo_sales(), "test_fixture"))
    client = TestClient(main_module.app)
    response = client.post(
        "/api/production/plan",
        json={
            "inventory": [
                {"product_name": "Butter Croissant", "usable_inventory": 50, "salvage_value": 0.25}
            ]
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["data_source"] == "test_fixture"
    croissant = next(row for row in payload["products"] if row["product_name"] == "Butter Croissant")
    assert croissant["inventory_source"] == "operator_entered"
    assert croissant["usable_inventory"] == 50
