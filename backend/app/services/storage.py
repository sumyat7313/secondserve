"""Local CSV storage with optional Supabase persistence."""
from __future__ import annotations

import csv
import logging
import os
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from backend.app.services.data_pipeline import (
    frame_to_records,
    normalize_sales_frame,
    read_sales_csv,
)

logger = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATA_FILE = PROJECT_ROOT / "data" / "sales.csv"


def data_file_path() -> Path:
    configured = os.getenv("DATA_FILE")
    return Path(configured).expanduser().resolve() if configured else DEFAULT_DATA_FILE


def supabase_is_configured() -> bool:
    return bool(os.getenv("SUPABASE_URL") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"))


@lru_cache(maxsize=1)
def get_supabase_client():
    if not supabase_is_configured():
        return None
    try:
        from supabase import create_client

        return create_client(
            os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"]
        )
    except Exception as exc:  # optional integration should not block local development
        logger.warning("Supabase client could not be created: %s", exc)
        return None


def load_local_sales_frame() -> pd.DataFrame:
    path = data_file_path()
    if not path.exists():
        raise FileNotFoundError(
            f"Sales data was not found at {path}. Generate it with: "
            "python -m backend.scripts.generate_synthetic_data --days 120"
        )
    return read_sales_csv(str(path))


def load_sales_frame() -> tuple[pd.DataFrame, str]:
    """Prefer Supabase when it contains data; otherwise use the local CSV seed."""
    client = get_supabase_client()
    if client is not None:
        try:
            response = (
                client.table("sales")
                .select(
                    "sales_date,units_sold,selling_price,production_cost,promotion,"
                    "units_produced,opening_stock,discarded_units,stockout_flag,products(name)"
                )
                .order("sales_date")
                .limit(10000)
                .execute()
            )
            rows = response.data or []
            if rows:
                flattened = []
                for row in rows:
                    product = row.get("products") or {}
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


def sync_sales_to_supabase(frame: pd.DataFrame) -> int:
    """Upsert products and their daily sales into Supabase using the service key."""
    client = get_supabase_client()
    if client is None:
        return 0

    canonical = normalize_sales_frame(frame)
    names = sorted(canonical["product_name"].unique().tolist())
    products_payload: list[dict[str, Any]] = []
    for name in names:
        rows = canonical[canonical["product_name"] == name]
        price = rows["selling_price"].dropna()
        cost = rows["production_cost"].dropna()
        products_payload.append(
            {
                "name": name,
                "category": "bakery",
                "selling_price": float(price.mean()) if not price.empty else None,
                "production_cost": float(cost.mean()) if not cost.empty else None,
            }
        )

    client.table("products").upsert(products_payload, on_conflict="name").execute()
    product_response = client.table("products").select("id,name").in_("name", names).execute()
    product_ids = {item["name"]: item["id"] for item in (product_response.data or [])}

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
    if records:
        client.table("sales").upsert(
            records, on_conflict="product_id,sales_date"
        ).execute()
    return len(records)


def import_sales_rows(new_rows: pd.DataFrame) -> dict[str, Any]:
    """Merge incoming rows into local history and optionally sync them remotely."""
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
    """Return the local event log path, alongside the configured sales CSV."""
    return data_file_path().parent / "surplus_events.csv"


def load_surplus_events(limit: int = 100) -> list[dict[str, Any]]:
    """Load the most recently recorded surplus outcomes from local CSV."""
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


def save_surplus_event(event: dict[str, Any]) -> dict[str, Any]:
    """Append an operator-recorded surplus outcome to the local event log."""
    path = surplus_events_file_path()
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
    return record
