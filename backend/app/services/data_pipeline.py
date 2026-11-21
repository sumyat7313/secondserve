"""CSV ingestion, validation, and canonicalisation for SecondServe sales data."""
from __future__ import annotations

from io import StringIO
from typing import Iterable

import numpy as np
import pandas as pd


class DataValidationError(ValueError):
    """Raised when an uploaded sales file cannot be safely imported."""


ALIASES = {
    "sales_date": "date",
    "transaction_date": "date",
    "product": "product_name",
    "item": "product_name",
    "quantity_sold": "units_sold",
    "sales_units": "units_sold",
}
REQUIRED_COLUMNS = {"date", "product_name", "units_sold"}
NUMERIC_COLUMNS = (
    "units_sold",
    "selling_price",
    "production_cost",
    "units_produced",
    "opening_stock",
    "discarded_units",
)
INTEGER_COLUMNS = {
    "units_sold",
    "units_produced",
    "opening_stock",
    "discarded_units",
}
OPTIONAL_NUMERIC_COLUMNS = (
    "selling_price",
    "production_cost",
    "units_produced",
    "opening_stock",
    "discarded_units",
)
BOOLEAN_COLUMNS = ("promotion", "stockout_flag")
CANONICAL_COLUMNS = [
    "date",
    "product_name",
    "units_sold",
    "selling_price",
    "production_cost",
    "promotion",
    "units_produced",
    "opening_stock",
    "discarded_units",
    "stockout_flag",
]


def _parse_boolean_column(series: pd.Series, column: str) -> pd.Series:
    truthy = {"true", "1", "yes", "y", "on"}
    falsy = {"false", "0", "no", "n", "off", ""}

    def parse(value: object) -> bool:
        if pd.isna(value):
            return False
        if isinstance(value, (bool, np.bool_)):
            return bool(value)
        if isinstance(value, (int, np.integer, float, np.floating)) and value in (0, 1):
            return bool(value)
        normalized = str(value).strip().lower()
        if normalized in truthy:
            return True
        if normalized in falsy:
            return False
        raise DataValidationError(
            f"Column '{column}' contains '{value}', which is not a recognised boolean. "
            "Use true/false, yes/no, or 1/0."
        )

    return series.map(parse).astype(bool)


def normalize_sales_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Validate a DataFrame and return SecondServe's canonical column layout."""
    if frame is None or frame.empty:
        raise DataValidationError("The CSV contains no sales rows.")

    result = frame.copy()
    result.columns = [str(col).strip().lower() for col in result.columns]
    result = result.rename(columns={k: v for k, v in ALIASES.items() if k in result.columns})

    missing = REQUIRED_COLUMNS - set(result.columns)
    if missing:
        raise DataValidationError(
            "Missing required column(s): " + ", ".join(sorted(missing)) + ". "
            "Required columns are date, product_name, and units_sold."
        )

    result["product_name"] = result["product_name"].astype("string").str.strip()
    if result["product_name"].isna().any() or (result["product_name"] == "").any():
        raise DataValidationError("Column 'product_name' contains a blank product name.")

    try:
        result["date"] = pd.to_datetime(result["date"], errors="raise").dt.normalize()
    except (ValueError, TypeError, OverflowError) as exc:
        raise DataValidationError("Column 'date' contains an invalid date.") from exc

    for column in CANONICAL_COLUMNS:
        if column not in result.columns:
            if column in BOOLEAN_COLUMNS:
                result[column] = False
            else:
                result[column] = np.nan

    for column in NUMERIC_COLUMNS:
        try:
            result[column] = pd.to_numeric(result[column], errors="raise")
        except (ValueError, TypeError) as exc:
            raise DataValidationError(f"Column '{column}' must contain numeric values.") from exc
        non_null = result[column].dropna()
        if (non_null < 0).any():
            raise DataValidationError(f"Column '{column}' cannot contain negative values.")
        if column in INTEGER_COLUMNS:
            fractional = non_null.mod(1).ne(0)
            if fractional.any():
                raise DataValidationError(f"Column '{column}' must contain whole numbers.")
            result[column] = result[column].astype("Int64")

    if result["units_sold"].isna().any():
        raise DataValidationError("Column 'units_sold' cannot contain blank values.")
    result["units_sold"] = result["units_sold"].astype("int64")

    for column in BOOLEAN_COLUMNS:
        result[column] = _parse_boolean_column(result[column], column)

    duplicate_mask = result.duplicated(subset=["date", "product_name"], keep=False)
    if duplicate_mask.any():
        examples = result.loc[duplicate_mask, ["date", "product_name"]].head(3)
        formatted = ", ".join(
            f"{row.date.date()} / {row.product_name}" for row in examples.itertuples()
        )
        raise DataValidationError(
            "Duplicate date/product rows found. Aggregate them before importing. "
            f"Examples: {formatted}."
        )

    return result[CANONICAL_COLUMNS].sort_values(["date", "product_name"]).reset_index(drop=True)


def parse_sales_csv(file_content: bytes | str) -> pd.DataFrame:
    """Read and validate uploaded CSV bytes or text."""
    try:
        text = file_content.decode("utf-8-sig") if isinstance(file_content, bytes) else file_content
    except UnicodeDecodeError as exc:
        raise DataValidationError("CSV must be encoded as UTF-8.") from exc

    try:
        raw = pd.read_csv(StringIO(text))
    except Exception as exc:  # pandas raises several parser-specific exception types
        raise DataValidationError(f"Could not read CSV: {exc}") from exc
    return normalize_sales_frame(raw)


def read_sales_csv(path: str) -> pd.DataFrame:
    """Read a local CSV file using the same validation rules as uploads."""
    try:
        raw = pd.read_csv(path)
    except FileNotFoundError:
        raise
    except Exception as exc:
        raise DataValidationError(f"Could not read sales file '{path}': {exc}") from exc
    return normalize_sales_frame(raw)


def frame_to_records(frame: pd.DataFrame) -> list[dict]:
    """Convert canonical rows into JSON-/database-friendly Python values."""
    records: list[dict] = []
    for row in frame.to_dict(orient="records"):
        record: dict = {}
        for key, value in row.items():
            if pd.isna(value):
                record[key] = None
            elif key == "date":
                record[key] = pd.Timestamp(value).date().isoformat()
            elif isinstance(value, (np.integer,)):
                record[key] = int(value)
            elif isinstance(value, (np.floating,)):
                record[key] = float(value)
            elif isinstance(value, (np.bool_,)):
                record[key] = bool(value)
            else:
                record[key] = value
        records.append(record)
    return records
