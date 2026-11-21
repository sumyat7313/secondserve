import pandas as pd
import pytest

from backend.app.services.data_pipeline import DataValidationError, normalize_sales_frame, parse_sales_csv


def test_accepts_minimum_required_columns_and_adds_optional_defaults():
    frame = normalize_sales_frame(
        pd.DataFrame({"date": ["2026-11-01"], "product_name": ["Croissant"], "units_sold": [12]})
    )
    assert len(frame) == 1
    assert frame.loc[0, "units_sold"] == 12
    assert frame.loc[0, "promotion"] is False or not frame.loc[0, "promotion"]


def test_supports_common_column_aliases():
    frame = parse_sales_csv("sales_date,product,quantity_sold\n2026-11-01,Croissant,12\n")
    assert frame.loc[0, "product_name"] == "Croissant"
    assert frame.loc[0, "units_sold"] == 12


def test_rejects_negative_units():
    with pytest.raises(DataValidationError, match="cannot contain negative"):
        normalize_sales_frame(
            pd.DataFrame({"date": ["2026-11-01"], "product_name": ["Croissant"], "units_sold": [-1]})
        )


def test_rejects_duplicate_product_date_rows():
    with pytest.raises(DataValidationError, match="Duplicate"):
        normalize_sales_frame(
            pd.DataFrame(
                {
                    "date": ["2026-11-01", "2026-11-01"],
                    "product_name": ["Croissant", "Croissant"],
                    "units_sold": [12, 13],
                }
            )
        )


def test_rejects_unknown_boolean_values():
    with pytest.raises(DataValidationError, match="not a recognised boolean"):
        normalize_sales_frame(
            pd.DataFrame(
                {
                    "date": ["2026-11-01"],
                    "product_name": ["Croissant"],
                    "units_sold": [12],
                    "promotion": ["maybe"],
                }
            )
        )
