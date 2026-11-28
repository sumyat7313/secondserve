"""Calendar-date helpers for forecast and production planning."""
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
