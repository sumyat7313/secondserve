"""Upload the local synthetic sales dataset to Supabase (optional)."""
from backend.app.services.storage import load_local_sales_frame, sync_sales_to_supabase, supabase_is_configured


def main() -> None:
    if not supabase_is_configured():
        raise SystemExit("Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in your .env first.")
    frame = load_local_sales_frame()
    count = sync_sales_to_supabase(frame)
    print(f"Synced {count:,} sales rows to Supabase.")
    print("The uploaded records are synthetic demo data.")


if __name__ == "__main__":
    main()
