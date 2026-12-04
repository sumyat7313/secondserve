"""Local CSV storage with optional Supabase persistence.

Supabase credentials are read only by the FastAPI process. Local CSV remains a
fallback and a local mirror for imported sales and recorded surplus outcomes.
"""
from __future__ import annotations

import csv
import logging
import os
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from backend.app.services.data_pipeline import (
    frame_to_records,
    normalize_sales_frame,
    read_sales_csv,
)

logger = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATA_FILE = PROJECT_ROOT / "data" / "sales.csv"
SUPABASE_PAGE_SIZE = 1000
SUPABASE_WRITE_BATCH_SIZE = 500


def data_file_path() -> Path:
    configured = os.getenv("DATA_FILE")
    if configured:
        return Path(configured).expanduser().resolve()
    bundled = Path(__file__).resolve().parents[2] / "data" / "sales.csv"
    if DEFAULT_DATA_FILE.exists():
        return DEFAULT_DATA_FILE
    return bundled if bundled.exists() else DEFAULT_DATA_FILE


def _supabase_server_key() -> str | None:
    """Prefer current Supabase secret keys; accept legacy service_role for transition."""
    return os.getenv("SUPABASE_SECRET_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY")


def supabase_is_configured() -> bool:
    return bool(os.getenv("SUPABASE_URL") and _supabase_server_key())


@lru_cache(maxsize=1)

def get_supabase_client():
    """Create a privileged server-side Supabase client."""
    if not supabase_is_configured():
        return None

    try:
        from supabase import create_client

        url = os.getenv("SUPABASE_URL", "").strip()

        legacy_key = os.getenv(
            "SUPABASE_SERVICE_ROLE_KEY", ""
        ).strip()

        secret_key = os.getenv(
            "SUPABASE_SECRET_KEY", ""
        ).strip()

        # Temporarily prioritise the legacy service-role JWT.
        key = legacy_key or secret_key

        client = create_client(url, key)

        # Only remove Authorization for the newer opaque Secret key.
        # The legacy service-role JWT must retain its Bearer header.
        if key.startswith("sb_secret_"):
            client.postgrest.session.headers.pop(
                "Authorization", None
            )

        return client

    except Exception as exc:
        logger.warning(
            "Supabase client could not be created: %s",
            exc,
        )
        return None




def reset_supabase_client() -> None:
    """Clear the process-local client cache (useful after changing environment)."""
    get_supabase_client.cache_clear()


def _response_rows(response: Any) -> list[dict[str, Any]]:
    rows = getattr(response, "data", None) or []
    return [row for row in rows if isinstance(row, dict)]


def _chunks(items: list[dict[str, Any]], size: int = SUPABASE_WRITE_BATCH_SIZE):
    for start in range(0, len(items), size):
        yield items[start : start + size]


def get_storage_status() -> dict[str, Any]:
    """Return a safe connection summary; never return URLs or credentials."""
    local_path = data_file_path()
    base = {
        "local_csv_available": local_path.exists(),
        "supabase_configured": supabase_is_configured(),
        "supabase_connected": False,
        "sales_storage": "local_csv",
        "surplus_events_storage": "local_csv",
        "forecast_storage": "not_persisted_without_supabase",
        "production_storage": "not_persisted_without_supabase",
    }
    if not base["supabase_configured"]:
        base["mode"] = "local_csv"
        base["message"] = "Supabase is not configured. The application is using local CSV storage."
        return base

    client = get_supabase_client()
    if client is None:
        base["mode"] = "local_csv"
        base["message"] = "Supabase credentials are present, but the client could not be created. Check the backend .env file."
        return base

    try:
        # Probe every table used by the current persistence layer, not just products.
        for table_name in (
            "products",
            "sales",
            "forecasts",
            "production_recommendations",
            "surplus_events",
            "inventory_snapshots",
        ):
            client.table(table_name).select("id").limit(1).execute()
        base.update(
            {
                "supabase_connected": True,
                "sales_storage": "supabase_with_local_fallback",
                "surplus_events_storage": "supabase_with_local_mirror",
                "forecast_storage": "supabase_with_local_fallback",
                "production_storage": "supabase_with_local_fallback",
                "mode": "supabase",
                "message": "Supabase is connected. Sales, forecasts, production plans and surplus outcomes can be persisted remotely.",
            }
        )
    except Exception as exc:
        logger.warning("Supabase connection check failed: %s", exc)
        base["mode"] = "local_csv"
        base["message"] = "Supabase is configured but unavailable. Local CSV fallback remains active. Check SQL schema, URL and service-role key."
    return base


def load_local_sales_frame() -> pd.DataFrame:
    path = data_file_path()
    if not path.exists():
        raise FileNotFoundError(
            f"Sales data was not found at {path}. Generate it with: "
            "python -m backend.scripts.generate_synthetic_data --days 120"
        )
    return read_sales_csv(str(path))


def load_sales_frame() -> tuple[pd.DataFrame, str]:
    """Prefer Supabase sales when present; otherwise use the local CSV seed."""
    client = get_supabase_client()
    if client is not None:
        try:
            columns = (
                "sales_date,units_sold,selling_price,production_cost,promotion,"
                "units_produced,opening_stock,discarded_units,stockout_flag,products(name)"
            )
            rows: list[dict[str, Any]] = []
            offset = 0
            while True:
                response = (
                    client.table("sales")
                    .select(columns)
                    .order("sales_date")
                    .range(offset, offset + SUPABASE_PAGE_SIZE - 1)
                    .execute()
                )
                page = _response_rows(response)
                rows.extend(page)
                if len(page) < SUPABASE_PAGE_SIZE:
                    break
                offset += SUPABASE_PAGE_SIZE
            if rows:
                flattened = []
                for row in rows:
                    product = row.get("products") or {}
                    if isinstance(product, list):
                        product = product[0] if product else {}
                    flattened.append(
                        {
                            "date": row.get("sales_date"),
                            "product_name": product.get("name", "Unknown product"),
                            "units_sold": row.get("units_sold"),
                            "selling_price": row.get("selling_price"),
                            "production_cost": row.get("production_cost"),
                            "promotion": row.get("promotion", False),
                            "units_produced": row.get("units_produced"),
                            "opening_stock": row.get("opening_stock"),
                            "discarded_units": row.get("discarded_units"),
                            "stockout_flag": row.get("stockout_flag", False),
                        }
                    )
                return normalize_sales_frame(pd.DataFrame(flattened)), "supabase"
        except Exception as exc:
            logger.warning("Could not read Supabase sales; falling back to local CSV: %s", exc)

    return load_local_sales_frame(), "local_csv"


def save_local_sales_frame(frame: pd.DataFrame) -> None:
    path = data_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    canonical = normalize_sales_frame(frame)
    canonical.to_csv(path, index=False, date_format="%Y-%m-%d")


def _ensure_product_ids(client: Any, names: Iterable[str], sales_frame: pd.DataFrame | None = None) -> dict[str, str]:
    """Upsert product names and return their database IDs."""
    normalized_names = sorted({str(name).strip() for name in names if str(name).strip()})
    if not normalized_names:
        return {}

    payload: list[dict[str, Any]] = []
    for name in normalized_names:
        product: dict[str, Any] = {"name": name, "category": "bakery"}
        if sales_frame is not None:
            rows = sales_frame[sales_frame["product_name"] == name]
            prices = pd.to_numeric(rows["selling_price"], errors="coerce").dropna()
            costs = pd.to_numeric(rows["production_cost"], errors="coerce").dropna()
            if not prices.empty:
                product["selling_price"] = float(prices.mean())
            if not costs.empty:
                product["production_cost"] = float(costs.mean())
        payload.append(product)

    for batch in _chunks(payload):
        client.table("products").upsert(batch, on_conflict="name").execute()

    response = client.table("products").select("id,name").in_("name", normalized_names).execute()
    return {str(item["name"]): str(item["id"]) for item in _response_rows(response) if item.get("id")}


def sync_sales_to_supabase(frame: pd.DataFrame) -> int:
    """Upsert products and daily sales into Supabase using the service key."""
    client = get_supabase_client()
    if client is None:
        return 0

    canonical = normalize_sales_frame(frame)
    product_ids = _ensure_product_ids(client, canonical["product_name"].unique(), canonical)
    records = []
    for row in frame_to_records(canonical):
        product_id = product_ids.get(row["product_name"])
        if not product_id:
            continue
        records.append(
            {
                "product_id": product_id,
                "sales_date": row["date"],
                "units_sold": row["units_sold"],
                "selling_price": row["selling_price"],
                "production_cost": row["production_cost"],
                "promotion": row["promotion"],
                "units_produced": row["units_produced"],
                "opening_stock": row["opening_stock"],
                "discarded_units": row["discarded_units"],
                "stockout_flag": row["stockout_flag"],
            }
        )
    for batch in _chunks(records):
        client.table("sales").upsert(batch, on_conflict="product_id,sales_date").execute()
    return len(records)


def save_forecasts_to_supabase(result: dict[str, Any]) -> int:
    """Persist a generated forecast snapshot. Safe to call with Supabase disabled."""
    client = get_supabase_client()
    if client is None:
        return 0
    forecasts = result.get("forecasts") or []
    if not forecasts:
        return 0
    names = [row.get("product_name", "") for row in forecasts]
    product_ids = _ensure_product_ids(client, names)
    selection = result.get("model_selection") or {}
    model_name = str(selection.get("selected_model") or result.get("model") or "unknown")
    generated_at = result.get("generated_at") or datetime.now(timezone.utc).isoformat()
    records = []
    for row in forecasts:
        product_id = product_ids.get(str(row.get("product_name", "")))
        if not product_id:
            continue
        lower = max(0.0, float(row.get("lower_bound", 0.0)))
        upper = max(lower, float(row.get("upper_bound", lower)))
        records.append(
            {
                "product_id": product_id,
                "forecast_date": str(row["date"]),
                "model_name": model_name,
                "predicted_demand": max(0.0, float(row["predicted_demand"])),
                "lower_bound": lower,
                "upper_bound": upper,
                "training_observations": int(row.get("training_observations", 0)),
                "generated_at": generated_at,
            }
        )
    for batch in _chunks(records):
        client.table("forecasts").upsert(
            batch, on_conflict="product_id,forecast_date,model_name"
        ).execute()
    return len(records)


def save_production_recommendations_to_supabase(plan: dict[str, Any]) -> int:
    """Persist a generated production plan, retaining existing operator statuses."""
    client = get_supabase_client()
    if client is None:
        return 0
    products = [row for row in (plan.get("products") or []) if row.get("recommended_units") is not None]
    if not products:
        return 0
    product_ids = _ensure_product_ids(client, [row["product_name"] for row in products])
    production_date = str(plan["production_date"])
    ids = list(product_ids.values())
    existing_status: dict[str, str] = {}
    if ids:
        existing_response = (
            client.table("production_recommendations")
            .select("product_id,status")
            .eq("production_date", production_date)
            .in_("product_id", ids)
            .execute()
        )
        existing_status = {
            str(row["product_id"]): str(row.get("status", "proposed"))
            for row in _response_rows(existing_response)
        }

    records = []
    for row in products:
        product_id = product_ids.get(str(row["product_name"]))
        if not product_id:
            continue
        records.append(
            {
                "product_id": product_id,
                "production_date": production_date,
                "predicted_demand": float(row["predicted_demand"]),
                "usable_inventory": int(row["usable_inventory"]),
                "recommended_units": int(row["recommended_units"]),
                "underage_cost": row.get("unit_underage_cost"),
                "overage_cost": row.get("unit_overage_cost"),
                "status": existing_status.get(product_id, "proposed"),
            }
        )
    for batch in _chunks(records):
        client.table("production_recommendations").upsert(
            batch, on_conflict="product_id,production_date"
        ).execute()
    return len(records)


def record_inventory_snapshots(entries: list[dict[str, Any]], *, source: str) -> int:
    """Persist physical inventory counts as append-only operational snapshots."""
    client = get_supabase_client()
    if client is None or not entries:
        return 0
    names = [entry.get("product_name", "") for entry in entries]
    product_ids = _ensure_product_ids(client, names)
    captured_at = datetime.now(timezone.utc).isoformat()
    records = []
    for entry in entries:
        product_id = product_ids.get(str(entry.get("product_name", "")))
        if not product_id:
            continue
        records.append(
            {
                "product_id": product_id,
                "snapshot_date": str(entry.get("snapshot_date") or datetime.now().date().isoformat()),
                "captured_at": captured_at,
                "quantity_on_hand": int(entry["quantity_on_hand"]),
                "source": source,
                "notes": entry.get("notes"),
            }
        )
    for batch in _chunks(records):
        client.table("inventory_snapshots").insert(batch).execute()
    return len(records)


def import_sales_rows(new_rows: pd.DataFrame) -> dict[str, Any]:
    """Merge incoming rows locally and sync to Supabase when configured."""
    incoming = normalize_sales_frame(new_rows)
    path = data_file_path()
    if path.exists():
        existing = read_sales_csv(str(path))
        merged = pd.concat([existing, incoming], ignore_index=True)
        merged = merged.drop_duplicates(subset=["date", "product_name"], keep="last")
        merged = normalize_sales_frame(merged)
    else:
        merged = incoming

    save_local_sales_frame(merged)
    synced_rows = 0
    sync_warning = None
    if get_supabase_client() is not None:
        try:
            synced_rows = sync_sales_to_supabase(incoming)
        except Exception as exc:
            sync_warning = str(exc)
            logger.exception("Imported CSV locally, but Supabase sync failed")

    return {
        "imported_rows": int(len(incoming)),
        "total_local_rows": int(len(merged)),
        "storage": "local_csv+supabase" if get_supabase_client() is not None and not sync_warning else "local_csv",
        "supabase_rows_synced": int(synced_rows),
        "warning": sync_warning,
    }


SURPLUS_EVENT_COLUMNS = [
    "event_id",
    "recorded_at",
    "event_date",
    "product_name",
    "projected_surplus_units",
    "action_taken",
    "outcome_units",
    "notes",
]


def surplus_events_file_path() -> Path:
    primary = data_file_path().parent / "surplus_events.csv"
    fallback = Path("/tmp/secondserve/surplus_events.csv")
    return fallback if fallback.exists() else primary


def _load_surplus_events_local(limit: int = 100) -> list[dict[str, Any]]:
    path = surplus_events_file_path()
    if not path.exists():
        return []
    with path.open("r", newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    rows.sort(key=lambda row: row.get("recorded_at", ""), reverse=True)
    result: list[dict[str, Any]] = []
    for row in rows[: max(1, min(int(limit), 500))]:
        for field in ("projected_surplus_units", "outcome_units"):
            try:
                row[field] = int(row[field])
            except (TypeError, ValueError):
                row[field] = 0
        result.append(row)
    return result


def load_surplus_events(limit: int = 100) -> list[dict[str, Any]]:
    """Read recent events from Supabase first, falling back to local CSV."""
    client = get_supabase_client()
    if client is not None:
        try:
            response = (
                client.table("surplus_events")
                .select("id,event_date,projected_surplus_units,action_taken,outcome_units,notes,created_at,products(name)")
                .order("created_at", desc=True)
                .limit(max(1, min(int(limit), 500)))
                .execute()
            )
            rows = _response_rows(response)
            remote_events = []
            for row in rows:
                product = row.get("products") or {}
                if isinstance(product, list):
                    product = product[0] if product else {}
                remote_events.append(
                    {
                        "event_id": str(row.get("id", "")),
                        "recorded_at": row.get("created_at"),
                        "event_date": row.get("event_date"),
                        "product_name": product.get("name", "Unknown product"),
                        "projected_surplus_units": int(row.get("projected_surplus_units") or 0),
                        "action_taken": row.get("action_taken") or "none",
                        "outcome_units": int(row.get("outcome_units") or 0),
                        "notes": row.get("notes") or "",
                    }
                )
            # Include older local-only events from before Supabase was configured.
            # event_id is stable, so mirrored rows are deduplicated safely.
            combined = {str(row.get("event_id")): row for row in _load_surplus_events_local(limit=500)}
            combined.update({str(row.get("event_id")): row for row in remote_events})
            return sorted(
                combined.values(), key=lambda item: str(item.get("recorded_at") or ""), reverse=True
            )[: max(1, min(int(limit), 500))]
        except Exception as exc:
            logger.warning("Could not read Supabase surplus events; falling back to local CSV: %s", exc)
    return _load_surplus_events_local(limit)


def save_surplus_event(event: dict[str, Any]) -> dict[str, Any]:
    """Write an event locally and attempt a remote insert; local remains fallback."""
    path = surplus_events_file_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        path = Path("/tmp/secondserve/surplus_events.csv")
        path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "event_id": str(uuid.uuid4()),
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "event_date": str(event["event_date"]),
        "product_name": str(event["product_name"]).strip(),
        "projected_surplus_units": int(event["projected_surplus_units"]),
        "action_taken": str(event["action_taken"]),
        "outcome_units": int(event["outcome_units"]),
        "notes": str(event.get("notes") or "").strip(),
    }
    exists = path.exists()
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=SURPLUS_EVENT_COLUMNS)
        if not exists:
            writer.writeheader()
        writer.writerow(record)

    storage_mode = "local_csv"
    warning = None
    client = get_supabase_client()
    if client is not None:
        try:
            product_ids = _ensure_product_ids(client, [record["product_name"]])
            product_id = product_ids.get(record["product_name"])
            if not product_id:
                raise RuntimeError("Could not resolve the product in Supabase.")
            client.table("surplus_events").insert(
                {
                    "id": record["event_id"],
                    "product_id": product_id,
                    "event_date": record["event_date"],
                    "projected_surplus_units": record["projected_surplus_units"],
                    "action_taken": record["action_taken"],
                    "outcome_units": record["outcome_units"],
                    "notes": record["notes"],
                    "created_at": record["recorded_at"],
                }
            ).execute()
            storage_mode = "supabase+local_csv_mirror"
        except Exception as exc:
            warning = str(exc)
            logger.exception("Surplus outcome saved locally, but Supabase insert failed")

    response_record = dict(record)
    response_record["_storage"] = storage_mode
    if warning:
        response_record["_warning"] = warning
    return response_record


def save_forecast_and_plan_persistence(result: dict[str, Any], *, kind: str) -> dict[str, Any]:
    """Small orchestration helper for API endpoints; failures never block a demo response."""
    client = get_supabase_client()
    if client is None:
        return {"storage": "not_persisted", "saved_rows": 0, "warning": None}
    try:
        if kind == "forecast":
            count = save_forecasts_to_supabase(result)
            return {"storage": "supabase", "saved_rows": count, "warning": None}
        if kind == "production":
            count = save_production_recommendations_to_supabase(result)
            return {"storage": "supabase", "saved_rows": count, "warning": None}
        raise ValueError(f"Unsupported persistence kind: {kind}")
    except Exception as exc:
        logger.exception("Supabase %s persistence failed", kind)
        return {"storage": "not_persisted", "saved_rows": 0, "warning": str(exc)}
