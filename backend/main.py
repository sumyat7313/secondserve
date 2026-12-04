"""SecondServe FastAPI application."""
from __future__ import annotations

import sys
import types
from pathlib import Path

# Vercel runs this file with the backend folder as the service root, so the
# `backend` package name is not a parent directory. Keep both layouts working.
_HERE = Path(__file__).resolve().parent
if _HERE.name != "backend":
    _package = types.ModuleType("backend")
    _package.__path__ = [str(_HERE)]
    _package.__package__ = "backend"
    sys.modules.setdefault("backend", _package)
else:
    _root = str(_HERE.parent)
    if _root not in sys.path:
        sys.path.insert(0, _root)

import logging
import os
from datetime import date
from typing import Literal
from pathlib import Path

from pydantic import BaseModel, Field, model_validator

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from backend.app.services.analytics import build_performance_analytics
from backend.app.services.data_pipeline import DataValidationError, parse_sales_csv
from backend.app.services.forecasting import chronological_backtest, forecast_next_days
from backend.app.services.ml_forecasting import compare_forecast_models
from backend.app.services.production import build_production_plan
from backend.app.services.storage import (
    get_storage_status,
    import_sales_rows,
    load_sales_frame,
    load_surplus_events,
    record_inventory_snapshots,
    save_forecast_and_plan_persistence,
    save_surplus_event,
)
from backend.app.services.surplus import build_surplus_analysis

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
origin_regex = os.getenv("FRONTEND_ORIGIN_REGEX", "").strip() or None
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=origin_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


class InventoryOverride(BaseModel):
    product_name: str = Field(min_length=1, max_length=120)
    usable_inventory: int = Field(ge=0)
    salvage_value: float = Field(default=0.0, ge=0)


class ProductionPlanRequest(BaseModel):
    production_date: date | None = None
    inventory: list[InventoryOverride] = Field(default_factory=list)


class SurplusInventoryInput(BaseModel):
    product_name: str = Field(min_length=1, max_length=120)
    current_stock: int = Field(ge=0)
    units_sold_today: int | None = Field(default=None, ge=0)
    markdown_discount_pct: float = Field(default=15.0, ge=0, le=80)


class SurplusAnalysisRequest(BaseModel):
    analysis_date: date | None = None
    hours_elapsed: float = Field(default=6.0, ge=0)
    operating_hours: float = Field(default=10.0, gt=0, le=24)
    inventory: list[SurplusInventoryInput] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_hours_and_products(self):
        if self.hours_elapsed > self.operating_hours:
            raise ValueError("Hours elapsed cannot exceed operating hours.")
        names = [item.product_name.strip().casefold() for item in self.inventory]
        if len(names) != len(set(names)):
            raise ValueError("Duplicate product names in inventory input.")
        return self


class SurplusOutcomeRequest(BaseModel):
    event_date: date
    product_name: str = Field(min_length=1, max_length=120)
    projected_surplus_units: int = Field(ge=0)
    action_taken: Literal["markdown", "redistribution", "staff_meal", "discarded", "none"]
    outcome_units: int = Field(ge=0)
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_outcome_quantity(self):
        # The projection is an estimate, not a physical cap. Actual outcomes
        # may be larger. "None" still means no units were handled.
        if self.action_taken == "none" and self.outcome_units != 0:
            raise ValueError("Outcome units must be zero when action taken is 'none'.")
        return self


@app.get("/api/health")
def health() -> dict:
    storage = get_storage_status()
    return {
        "status": "ok",
        "service": "secondserve-api",
        "supabase_configured": storage["supabase_configured"],
        "supabase_connected": storage["supabase_connected"],
        "storage_mode": storage["mode"],
    }


@app.get("/api/storage/status")
def storage_status() -> dict:
    """Show storage configuration and connectivity without exposing secrets."""
    return get_storage_status()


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
        result["persistence"] = save_forecast_and_plan_persistence(result, kind="forecast")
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
        comparison = compare_forecast_models(sales, test_days=test_days)
        selected_metrics = comparison["models"][comparison["selected_model"]]
        result["model_comparison"] = comparison
        result["metrics"]["gradient_boosting"] = comparison["models"]["hist_gradient_boosting"]
        result["metrics"]["last_week_same_day"] = comparison["models"]["last_week_same_day"]
        result["metrics"]["selected_model"] = comparison["selected_model"]
        result["metrics"]["selected_model_metrics"] = selected_metrics
        result["data_source"] = source
        return result
    except (FileNotFoundError, DataValidationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Backtest failed")
        raise HTTPException(status_code=500, detail="Backtest failed. Check API logs.") from exc


@app.post("/api/production/plan")
def production_plan(request: ProductionPlanRequest) -> dict:
    """Build an inventory-aware production plan for one forecast date."""
    try:
        sales, source = load_sales_frame()
        overrides: dict[str, dict] = {}
        for item in request.inventory:
            if item.product_name in overrides:
                raise HTTPException(
                    status_code=422,
                    detail=f"Duplicate inventory entry for '{item.product_name}'.",
                )
            overrides[item.product_name] = {
                "usable_inventory": item.usable_inventory,
                "salvage_value": item.salvage_value,
            }
        result = build_production_plan(
            sales,
            production_date=request.production_date,
            inventory_overrides=overrides,
        )
        result["data_source"] = source
        persistence = save_forecast_and_plan_persistence(result, kind="production")
        snapshot_rows = [
            {
                "product_name": item.product_name,
                "quantity_on_hand": item.usable_inventory,
                "snapshot_date": result["production_date"],
                "notes": "Operator-entered inventory for production planning.",
            }
            for item in request.inventory
        ]
        try:
            persistence["inventory_snapshots_saved"] = record_inventory_snapshots(
                snapshot_rows, source="production_plan"
            )
        except Exception as exc:
            logger.exception("Could not persist production inventory snapshots")
            persistence["inventory_snapshot_warning"] = str(exc)
        result["persistence"] = persistence
        return result
    except HTTPException:
        raise
    except (FileNotFoundError, DataValidationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Production plan generation failed")
        raise HTTPException(status_code=500, detail="Production plan generation failed. Check API logs.") from exc


@app.post("/api/surplus/analyze")
def surplus_analyze(request: SurplusAnalysisRequest) -> dict:
    """Estimate projected closing surplus from forecasts and an operator stock count."""
    try:
        sales, source = load_sales_frame()
        inventory_inputs = {
            item.product_name: {
                "current_stock": item.current_stock,
                "units_sold_today": item.units_sold_today,
                "markdown_discount_pct": item.markdown_discount_pct,
            }
            for item in request.inventory
        }
        result = build_surplus_analysis(
            sales,
            analysis_date=request.analysis_date,
            hours_elapsed=request.hours_elapsed,
            operating_hours=request.operating_hours,
            inventory_inputs=inventory_inputs,
        )
        result["data_source"] = source
        try:
            snapshot_rows = [
                {
                    "product_name": item.product_name,
                    "quantity_on_hand": item.current_stock,
                    "snapshot_date": result["analysis_date"],
                    "notes": "Operator-entered physical inventory for surplus analysis.",
                }
                for item in request.inventory
            ]
            result["inventory_snapshots_saved"] = record_inventory_snapshots(
                snapshot_rows, source="surplus_analysis"
            )
        except Exception as exc:
            logger.exception("Could not persist surplus inventory snapshots")
            result["inventory_snapshot_warning"] = str(exc)
        return result
    except (FileNotFoundError, DataValidationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Surplus analysis failed")
        raise HTTPException(status_code=500, detail="Surplus analysis failed. Check API logs.") from exc


@app.get("/api/surplus/events")
def surplus_events(limit: int = Query(default=50, ge=1, le=500)) -> dict:
    events = load_surplus_events(limit=limit)
    storage = get_storage_status()
    mode = "supabase+local_csv_mirror" if storage["supabase_connected"] else "local_csv"
    return {"events": events, "storage": mode}


@app.post("/api/surplus/events")
def create_surplus_event(request: SurplusOutcomeRequest) -> dict:
    record = save_surplus_event(request.model_dump())
    mode = record.pop("_storage", "local_csv")
    warning = record.pop("_warning", None)
    response = {"event": record, "storage": mode}
    if warning:
        response["warning"] = warning
    return response


@app.get("/api/analytics/performance")
def performance_analytics(test_days: int = Query(default=28, ge=7, le=90)) -> dict:
    """Return forecast backtesting, policy replay and recorded impact metrics."""
    try:
        sales, source = load_sales_frame()
        events = load_surplus_events(limit=500)
        return build_performance_analytics(
            sales,
            test_days=test_days,
            surplus_events=events,
            data_source=source,
        )
    except (FileNotFoundError, DataValidationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Performance analytics failed")
        raise HTTPException(status_code=500, detail="Performance analytics failed. Check API logs.") from exc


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
