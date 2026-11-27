
"""Upload local synthetic bakery sales to Supabase."""

import os
from pathlib import Path

from dotenv import dotenv_values


def main() -> None:
    # Locate the root SecondServe directory.
    project_root = Path(__file__).resolve().parents[2]
    env_file = project_root / ".env"

    if not env_file.is_file():
        raise SystemExit(f"Environment file not found: {env_file}")

    # Load credentials before importing the storage module.
    config = dotenv_values(env_file)

    for name in (
        "SUPABASE_URL",
        "SUPABASE_SECRET_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
    ):
        value = config.get(name)
        if value and value.strip():
            os.environ[name] = value.strip()

    url = os.getenv("SUPABASE_URL", "").strip()
    secret = (
        os.getenv("SUPABASE_SECRET_KEY", "").strip()
        or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    )

    if not url or not secret:
        raise SystemExit(
            "Check SUPABASE_URL and SUPABASE_SECRET_KEY in the root .env file."
        )

    # Import only functions that exist in storage.py.
    from backend.app.services.storage import (
        get_supabase_client,
        load_local_sales_frame,
        sync_sales_to_supabase,
    )

    client = get_supabase_client()

    if client is None:
        raise SystemExit(
            "Could not create Supabase client. Check your project URL and secret key."
        )

    frame = load_local_sales_frame()
    count = sync_sales_to_supabase(frame)

    if count == 0:
        raise SystemExit("No sales rows were uploaded.")

    print(f"Successfully synced {count:,} sales rows to Supabase.")
    print("The uploaded records are synthetic demo data.")


if __name__ == "__main__":
    main()
