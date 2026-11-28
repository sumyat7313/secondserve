#!/usr/bin/env python3
"""Apply the SecondServe calendar-date fix safely.

Run this script from the SecondServe project root (the folder containing
backend/). Existing files are backed up beside themselves with a .pre_date_fix
suffix. The script checks every expected code anchor before writing anything.
"""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path.cwd()


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"Expected exactly one occurrence for {label}; found {count}.")
    return text.replace(old, new, 1)


def replace_all(text: str, old: str, new: str, label: str, expected: int) -> str:
    count = text.count(old)
    if count != expected:
        raise RuntimeError(f"Expected {expected} occurrences for {label}; found {count}.")
    return text.replace(old, new)


def main() -> int:
    required = [
        ROOT / "backend/app/services/forecasting.py",
        ROOT / "backend/app/services/ml_forecasting.py",
        ROOT / "backend/app/services/production.py",
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    if missing:
        print("Run this script from the SecondServe project root. Missing:", ", ".join(missing))
        return 1

    updated: dict[Path, str] = {}
    originals: dict[Path, str] = {}

    # Shared calendar helper: the bakery app's calendar timezone is configurable.
    dates_path = ROOT / "backend/app/services/dates.py"
    dates_source = '''"""Calendar-date helpers for forecast and production planning."""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo


def app_today() -> date:
    """Return today's date in the configured bakery/app timezone.

    APP_TIMEZONE defaults to Singapore for the current SecondServe demo.
    Set it to an IANA timezone (for example, Asia/Kuala_Lumpur) when deploying
    for a bakery in another location.
    """
    timezone_name = os.getenv("APP_TIMEZONE", "Asia/Singapore")
    try:
        return datetime.now(ZoneInfo(timezone_name)).date()
    except Exception as exc:
        raise RuntimeError(
            f"Invalid APP_TIMEZONE '{timezone_name}'. Use an IANA timezone name."
        ) from exc


def first_forecast_date() -> date:
    """Return the next calendar day in the configured app timezone."""
    return app_today() + timedelta(days=1)
'''
    if dates_path.exists():
        existing_dates = dates_path.read_text(encoding="utf-8")
        if existing_dates != dates_source:
            raise RuntimeError(
                "backend/app/services/dates.py already exists with different content. "
                "No files were changed; inspect that file before applying this patch."
            )
    else:
        updated[dates_path] = dates_source

    # forecasting.py: future forecast dates are calendar dates, not last-CSV-date + 1.
    path = required[0]
    text = path.read_text(encoding="utf-8")
    originals[path] = text
    text = replace_once(
        text,
        "from datetime import timedelta\n",
        "from datetime import date, timedelta\n",
        "forecasting imports",
    )
    text = replace_once(
        text,
        "from backend.app.services.data_pipeline import normalize_sales_frame\n",
        "from backend.app.services.data_pipeline import normalize_sales_frame\nfrom backend.app.services.dates import first_forecast_date\n",
        "forecasting date-helper import",
    )
    text = replace_once(
        text,
        "def forecast_next_days_seasonal(sales: pd.DataFrame, horizon_days: int = 7) -> dict[str, Any]:\n",
        "def forecast_next_days_seasonal(\n    sales: pd.DataFrame,\n    horizon_days: int = 7,\n    *,\n    start_date: date | str | None = None,\n) -> dict[str, Any]:\n",
        "seasonal forecast signature",
    )
    text = replace_once(
        text,
        "    last_date = pd.Timestamp(canonical[\"date\"].max())\n    products = sorted(canonical[\"product_name\"].unique().tolist())\n",
        "    last_date = pd.Timestamp(canonical[\"date\"].max()).normalize()\n"
        "    requested_start = (\n"
        "        pd.Timestamp(start_date).normalize()\n"
        "        if start_date is not None\n"
        "        else pd.Timestamp(first_forecast_date())\n"
        "    )\n"
        "    # Never forecast on or before a date already present in the sales data.\n"
        "    forecast_start = max(requested_start, last_date + pd.Timedelta(days=1))\n"
        "    products = sorted(canonical[\"product_name\"].unique().tolist())\n",
        "seasonal forecast start-date calculation",
    )
    text = replace_once(
        text,
        "        target_date = last_date + pd.Timedelta(offset, unit=\"D\")\n",
        "        target_date = forecast_start + pd.Timedelta(offset - 1, unit=\"D\")\n",
        "seasonal target-date loop",
    )
    text = replace_once(
        text,
        '        "last_observed_date": last_date.date().isoformat(),\n        "horizon_days": horizon_days,\n',
        '        "last_observed_date": last_date.date().isoformat(),\n'
        '        "forecast_start_date": forecast_start.date().isoformat(),\n'
        '        "horizon_days": horizon_days,\n',
        "seasonal response dates",
    )
    text = replace_once(
        text,
        "def forecast_next_days(sales: pd.DataFrame, horizon_days: int = 7) -> dict[str, Any]:\n",
        "def forecast_next_days(\n    sales: pd.DataFrame,\n    horizon_days: int = 7,\n    *,\n    start_date: date | str | None = None,\n) -> dict[str, Any]:\n",
        "forecast dispatcher signature",
    )
    text = replace_once(
        text,
        "    return forecast_next_days_with_selection(sales, horizon_days=horizon_days)\n",
        "    return forecast_next_days_with_selection(\n"
        "        sales, horizon_days=horizon_days, start_date=start_date\n"
        "    )\n",
        "forecast dispatcher call",
    )
    updated[path] = text

    # ml_forecasting.py: keep both the selected ML model and seasonal fallback aligned.
    path = required[1]
    text = path.read_text(encoding="utf-8")
    originals[path] = text
    text = replace_once(text, "from copy import deepcopy\n", "from copy import deepcopy\nfrom datetime import date\n", "ML date import")
    text = replace_once(
        text,
        "from backend.app.services.data_pipeline import normalize_sales_frame\n",
        "from backend.app.services.data_pipeline import normalize_sales_frame\nfrom backend.app.services.dates import first_forecast_date\n",
        "ML date-helper import",
    )
    text = replace_once(
        text,
        "def _forecast_with_gradient_boosting(\n    canonical: pd.DataFrame,\n    horizon_days: int,\n    comparison: dict[str, Any],\n) -> dict[str, Any]:\n",
        "def _forecast_with_gradient_boosting(\n"
        "    canonical: pd.DataFrame,\n"
        "    horizon_days: int,\n"
        "    comparison: dict[str, Any],\n"
        "    start_date: date | str | None = None,\n"
        ") -> dict[str, Any]:\n",
        "gradient forecast signature",
    )
    text = replace_once(
        text,
        "    latest_date = pd.Timestamp(canonical[\"date\"].max()).normalize()\n    extended = canonical.copy()\n",
        "    latest_date = pd.Timestamp(canonical[\"date\"].max()).normalize()\n"
        "    requested_start = (\n"
        "        pd.Timestamp(start_date).normalize()\n"
        "        if start_date is not None\n"
        "        else pd.Timestamp(first_forecast_date())\n"
        "    )\n"
        "    forecast_start = max(requested_start, latest_date + pd.Timedelta(days=1))\n"
        "    extended = canonical.copy()\n",
        "gradient forecast start-date calculation",
    )
    text = replace_once(
        text,
        "        target_date = latest_date + pd.Timedelta(offset, unit=\"D\")\n",
        "        target_date = forecast_start + pd.Timedelta(offset - 1, unit=\"D\")\n",
        "gradient target-date loop",
    )
    text = replace_once(
        text,
        '        "last_observed_date": latest_date.date().isoformat(),\n        "horizon_days": int(horizon_days),\n',
        '        "last_observed_date": latest_date.date().isoformat(),\n'
        '        "forecast_start_date": forecast_start.date().isoformat(),\n'
        '        "horizon_days": int(horizon_days),\n',
        "gradient response dates",
    )
    text = replace_once(
        text,
        "def forecast_next_days_with_selection(sales: pd.DataFrame, horizon_days: int = 7) -> dict[str, Any]:\n",
        "def forecast_next_days_with_selection(\n"
        "    sales: pd.DataFrame,\n"
        "    horizon_days: int = 7,\n"
        "    *,\n"
        "    start_date: date | str | None = None,\n"
        ") -> dict[str, Any]:\n",
        "ML forecast dispatcher signature",
    )
    text = replace_all(
        text,
        "        result = forecast_next_days_seasonal(canonical, horizon_days=horizon_days)\n",
        "        result = forecast_next_days_seasonal(\n"
        "            canonical, horizon_days=horizon_days, start_date=start_date\n"
        "        )\n",
        "ML seasonal fallback calls",
        expected=2,
    )
    text = replace_once(
        text,
        "        return _forecast_with_gradient_boosting(canonical, horizon_days, comparison)\n",
        "        return _forecast_with_gradient_boosting(\n"
        "            canonical, horizon_days, comparison, start_date=start_date\n"
        "        )\n",
        "ML model forecast call",
    )
    updated[path] = text

    # production.py: default/allowed dates are relative to today's app calendar.
    path = required[2]
    text = path.read_text(encoding="utf-8")
    originals[path] = text
    text = replace_once(
        text,
        "from backend.app.services.data_pipeline import normalize_sales_frame\n",
        "from backend.app.services.data_pipeline import normalize_sales_frame\nfrom backend.app.services.dates import app_today\n",
        "production date-helper import",
    )
    text = replace_once(
        text,
        "    latest_sales_date = pd.Timestamp(canonical[\"date\"].max())\n"
        "    earliest_plan_date = latest_sales_date + pd.Timedelta(1, unit=\"D\")\n\n"
        "    if production_date is None:\n"
        "        target_date = earliest_plan_date\n"
        "    else:\n"
        "        target_date = pd.Timestamp(production_date).normalize()\n"
        "        if target_date <= latest_sales_date:\n"
        '            raise ValueError("Production date must be after the latest recorded sales date.")\n'
        "        if target_date > latest_sales_date + pd.Timedelta(14, unit=\"D\"):\n"
        '            raise ValueError("Production date must be within the next 14 days.")\n\n'
        "    day_offset = int((target_date - latest_sales_date).days)\n"
        "    forecast_payload = forecast_next_days(canonical, horizon_days=max(1, day_offset))\n",
        "    latest_sales_date = pd.Timestamp(canonical[\"date\"].max()).normalize()\n"
        "    today = pd.Timestamp(app_today()).normalize()\n"
        "    earliest_plan_date = max(\n"
        "        today + pd.Timedelta(days=1),\n"
        "        latest_sales_date + pd.Timedelta(days=1),\n"
        "    )\n"
        "    latest_allowed_date = today + pd.Timedelta(days=14)\n\n"
        "    if production_date is None:\n"
        "        target_date = earliest_plan_date\n"
        "    else:\n"
        "        target_date = pd.Timestamp(production_date).normalize()\n"
        "        if target_date <= today:\n"
        '            raise ValueError("Production date must be after today in the configured app timezone.")\n'
        "        if target_date <= latest_sales_date:\n"
        '            raise ValueError("Production date must be after the latest recorded sales date.")\n'
        "        if target_date > latest_allowed_date:\n"
        '            raise ValueError("Production date must be within the next 14 calendar days.")\n\n'
        "    day_offset = int((target_date - earliest_plan_date).days) + 1\n"
        "    forecast_payload = forecast_next_days(\n"
        "        canonical,\n"
        "        horizon_days=day_offset,\n"
        "        start_date=earliest_plan_date.date(),\n"
        "    )\n",
        "production date validation and forecast call",
    )
    updated[path] = text

    # All transformations succeeded. Only now write files, creating backups first.
    for path, original in originals.items():
        backup = path.with_name(path.name + ".pre_date_fix")
        if backup.exists():
            raise RuntimeError(f"Backup already exists: {backup}. No files were changed.")
        backup.write_text(original, encoding="utf-8")

    try:
        for path, content in updated.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
    except Exception:
        # Restore all source files if a write fails part-way through.
        for path, original in originals.items():
            path.write_text(original, encoding="utf-8")
        if dates_path in updated and dates_path.exists():
            dates_path.unlink()
        raise

    print("SecondServe date fix applied.")
    print("Created backups:")
    for path in originals:
        print(f"  {path.relative_to(ROOT)}.pre_date_fix")
    print("Added:")
    if dates_path in updated:
        print("  backend/app/services/dates.py")
    print("\nNext, run the backend tests and restart FastAPI.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"Patch not applied: {error}", file=sys.stderr)
        raise SystemExit(1)
