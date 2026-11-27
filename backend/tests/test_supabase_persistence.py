from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from backend.app.services import storage


@dataclass
class FakeResponse:
    data: list[dict[str, Any]]


class FakeSupabase:
    """Small in-memory Supabase query stub for persistence unit tests."""

    def __init__(self):
        self.tables: dict[str, list[dict[str, Any]]] = {}
        self._next_id = 1

    def table(self, name: str):
        return FakeQuery(self, name)

    def _id(self) -> str:
        value = f"fake-{self._next_id}"
        self._next_id += 1
        return value


class FakeQuery:
    def __init__(self, client: FakeSupabase, table: str):
        self.client = client
        self.name = table
        self.action = "select"
        self.payload: list[dict[str, Any]] = []
        self.conflict: list[str] = []
        self.filters: list[tuple[str, str, Any]] = []
        self.maximum: int | None = None
        self.ordering: tuple[str, bool] | None = None
        self.range_bounds: tuple[int, int] | None = None

    def select(self, *_args, **_kwargs):
        self.action = "select"
        return self

    def upsert(self, payload, on_conflict: str | None = None, **_kwargs):
        self.action = "upsert"
        self.payload = payload if isinstance(payload, list) else [payload]
        self.conflict = (on_conflict or "").split(",") if on_conflict else []
        return self

    def insert(self, payload, **_kwargs):
        self.action = "insert"
        self.payload = payload if isinstance(payload, list) else [payload]
        return self

    def in_(self, column: str, values: list[Any]):
        self.filters.append(("in", column, values))
        return self

    def eq(self, column: str, value: Any):
        self.filters.append(("eq", column, value))
        return self

    def order(self, column: str, desc: bool = False):
        self.ordering = (column, desc)
        return self

    def limit(self, count: int):
        self.maximum = count
        return self

    def range(self, start: int, end: int):
        self.range_bounds = (start, end)
        return self

    def execute(self):
        rows = self.client.tables.setdefault(self.name, [])
        if self.action == "upsert":
            for incoming in self.payload:
                existing = None
                if self.conflict:
                    existing = next(
                        (
                            row for row in rows
                            if all(row.get(key) == incoming.get(key) for key in self.conflict)
                        ),
                        None,
                    )
                if existing is None:
                    item = dict(incoming)
                    item.setdefault("id", self.client._id())
                    rows.append(item)
                else:
                    existing.update(incoming)
            return FakeResponse([dict(row) for row in self.payload])
        if self.action == "insert":
            inserted = []
            for incoming in self.payload:
                item = dict(incoming)
                item.setdefault("id", self.client._id())
                rows.append(item)
                inserted.append(dict(item))
            return FakeResponse(inserted)

        result = [dict(row) for row in rows]
        for filter_type, column, value in self.filters:
            if filter_type == "eq":
                result = [row for row in result if row.get(column) == value]
            elif filter_type == "in":
                result = [row for row in result if row.get(column) in value]
        if self.ordering:
            column, descending = self.ordering
            result.sort(key=lambda row: row.get(column) or "", reverse=descending)
        if self.range_bounds:
            start, end = self.range_bounds
            result = result[start : end + 1]
        if self.maximum is not None:
            result = result[: self.maximum]
        if self.name == "surplus_events":
            products_by_id = {row.get("id"): row.get("name") for row in self.client.tables.get("products", [])}
            for row in result:
                row["products"] = {"name": products_by_id.get(row.get("product_id"), "Unknown")}
        return FakeResponse(result)


def test_storage_status_reports_local_mode_without_credentials(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "data_file_path", lambda: tmp_path / "sales.csv")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    monkeypatch.setattr(storage, "get_supabase_client", lambda: None)

    status = storage.get_storage_status()

    assert status["mode"] == "local_csv"
    assert status["supabase_configured"] is False
    assert status["supabase_connected"] is False


def test_storage_status_checks_supabase_connectivity(monkeypatch):
    client = FakeSupabase()
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "test-only-secret")
    monkeypatch.setattr(storage, "get_supabase_client", lambda: client)

    status = storage.get_storage_status()

    # The stub exposes empty tables on demand, like an empty but valid schema.
    assert status["mode"] == "supabase"
    assert status["supabase_connected"] is True
    assert "test-only-secret" not in str(status)


def test_forecast_snapshots_are_upserted(monkeypatch):
    client = FakeSupabase()
    monkeypatch.setattr(storage, "get_supabase_client", lambda: client)
    result = {
        "model": "seasonal_weekday_median",
        "generated_at": "2026-11-27T10:00:00Z",
        "forecasts": [
            {
                "date": "2026-11-28",
                "product_name": "Croissant",
                "predicted_demand": 42.5,
                "lower_bound": 35,
                "upper_bound": 51,
                "training_observations": 80,
            }
        ],
    }

    saved = storage.save_forecasts_to_supabase(result)

    assert saved == 1
    row = client.tables["forecasts"][0]
    assert row["model_name"] == "seasonal_weekday_median"
    assert row["predicted_demand"] == 42.5


def test_production_plan_persists_recommendations_and_retains_status(monkeypatch):
    client = FakeSupabase()
    monkeypatch.setattr(storage, "get_supabase_client", lambda: client)
    product_ids = storage._ensure_product_ids(client, ["Croissant"])
    client.tables["production_recommendations"] = [
        {
            "id": "existing-recommendation",
            "product_id": product_ids["Croissant"],
            "production_date": "2026-11-28",
            "status": "accepted",
        }
    ]
    plan = {
        "production_date": "2026-11-28",
        "products": [
            {
                "product_name": "Croissant",
                "predicted_demand": 40,
                "usable_inventory": 5,
                "recommended_units": 37,
                "unit_underage_cost": 2.5,
                "unit_overage_cost": 1.0,
            }
        ],
    }

    saved = storage.save_production_recommendations_to_supabase(plan)

    assert saved == 1
    row = client.tables["production_recommendations"][0]
    assert row["recommended_units"] == 37
    assert row["status"] == "accepted"


def test_inventory_snapshots_are_persisted(monkeypatch):
    client = FakeSupabase()
    monkeypatch.setattr(storage, "get_supabase_client", lambda: client)

    saved = storage.record_inventory_snapshots(
        [{"product_name": "Croissant", "quantity_on_hand": 12, "snapshot_date": "2026-11-27"}],
        source="surplus_analysis",
    )

    assert saved == 1
    assert client.tables["inventory_snapshots"][0]["quantity_on_hand"] == 12
    assert client.tables["inventory_snapshots"][0]["source"] == "surplus_analysis"


def test_surplus_events_are_mirrored_and_read_from_supabase(monkeypatch, tmp_path):
    client = FakeSupabase()
    event_file = tmp_path / "surplus_events.csv"
    monkeypatch.setattr(storage, "get_supabase_client", lambda: client)
    monkeypatch.setattr(storage, "surplus_events_file_path", lambda: event_file)

    saved = storage.save_surplus_event(
        {
            "event_date": "2026-11-27",
            "product_name": "Croissant",
            "projected_surplus_units": 8,
            "action_taken": "markdown",
            "outcome_units": 5,
            "notes": "Sold at reduced price.",
        }
    )

    assert saved["_storage"] == "supabase+local_csv_mirror"
    assert event_file.exists()
    remote_events = storage.load_surplus_events(limit=10)
    assert len(remote_events) == 1
    assert remote_events[0]["product_name"] == "Croissant"
    assert remote_events[0]["outcome_units"] == 5


def test_surplus_event_falls_back_to_local_csv(monkeypatch, tmp_path):
    event_file = tmp_path / "surplus_events.csv"
    monkeypatch.setattr(storage, "get_supabase_client", lambda: None)
    monkeypatch.setattr(storage, "surplus_events_file_path", lambda: event_file)

    saved = storage.save_surplus_event(
        {
            "event_date": "2026-11-27",
            "product_name": "Croissant",
            "projected_surplus_units": 4,
            "action_taken": "discarded",
            "outcome_units": 4,
            "notes": "Demo fallback.",
        }
    )

    assert saved["_storage"] == "local_csv"
    assert len(storage.load_surplus_events(limit=10)) == 1


def test_persistence_helper_returns_local_mode_without_supabase(monkeypatch):
    monkeypatch.setattr(storage, "get_supabase_client", lambda: None)
    status = storage.save_forecast_and_plan_persistence({"forecasts": []}, kind="forecast")
    assert status == {"storage": "not_persisted", "saved_rows": 0, "warning": None}


def test_legacy_service_role_key_is_still_supported(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "legacy-test-key")
    assert storage.supabase_is_configured() is True
