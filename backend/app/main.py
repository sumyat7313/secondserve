"""SecondServe FastAPI application."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from backend.app.services.data_pipeline import DataValidationError, parse_sales_csv
from backend.app.services.forecasting import chronological_backtest, forecast_next_days
from backend.app.services.storage import (
    import_sales_rows,
    load_sales_frame,
    supabase_is_configured,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("secondserve")

app = FastAPI(
    title="SecondServe API",
    description="Demand forecasting and surplus intelligence for independent bakeries.",
    version="0.1.0",
)

allowed_origins = [
    origin.strip()
    for origin in os.getenv("FRONTEND_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "secondserve-api",
        "supabase_configured": supabase_is_configured(),
    }


@app.get("/api/products")
def products() -> dict:
    try:
        sales, source = load_sales_frame()
    except (FileNotFoundError, DataValidationError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    items = []
    for name, group in sales.groupby("product_name"):
        prices = group["selling_price"].dropna()
        costs = group["production_cost"].dropna()
        items.append(
            {
                "product_name": name,
                "average_selling_price": round(float(prices.mean()), 2) if not prices.empty else None,
                "average_production_cost": round(float(costs.mean()), 2) if not costs.empty else None,
                "sales_days": int(len(group)),
            }
        )
    return {"source": source, "products": sorted(items, key=lambda item: item["product_name"])}


@app.get("/api/forecast")
def forecast(days: int = Query(default=7, ge=1, le=14)) -> dict:
    try:
        sales, source = load_sales_frame()
        result = forecast_next_days(sales, horizon_days=days)
        result["data_source"] = source
        return result
    except (FileNotFoundError, DataValidationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Forecast generation failed")
        raise HTTPException(status_code=500, detail="Forecast generation failed. Check API logs.") from exc


@app.get("/api/forecast/backtest")
def backtest(test_days: int = Query(default=28, ge=7, le=90)) -> dict:
    try:
        sales, source = load_sales_frame()
        result = chronological_backtest(sales, test_days=test_days)
        result["data_source"] = source
        return result
    except (FileNotFoundError, DataValidationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Backtest failed")
        raise HTTPException(status_code=500, detail="Backtest failed. Check API logs.") from exc


@app.post("/api/sales/import")
async def import_sales(file: UploadFile = File(...)) -> dict:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a .csv file.")
    contents = await file.read()
    if len(contents) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="CSV is too large. Maximum upload size is 5 MB.")
    try:
        incoming = parse_sales_csv(contents)
        return import_sales_rows(incoming)
    except DataValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("CSV import failed")
        raise HTTPException(status_code=500, detail="CSV import failed. Check API logs.") from exc
