from pathlib import Path

import pandas as pd
import pytest

import pipeline
from pipeline import (
    DataQualityError,
    clean,
    load_raw,
    parse_number,
    revenue_by_region,
    run,
)

HEADER = "Order ID,Region,Product,Quantity ,Unit Price,Discount,Order Date\n"


def write_csv(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "sales.csv"
    path.write_text(HEADER + body)
    return path


def clean_csv(tmp_path: Path, body: str) -> tuple[pd.DataFrame, dict[str, int]]:
    return clean(load_raw(write_csv(tmp_path, body)))


def test_parse_number_handles_separators():
    values = pd.Series(["1 762", "59,00", "59.00", "", "-3", "1 000"], name="x")
    assert parse_number(values).tolist()[:3] == [1762, 59.0, 59.0]
    assert pd.isna(parse_number(values).iloc[3])
    assert parse_number(values).tolist()[4:] == [-3, 1000]


def test_parse_number_fails_on_text():
    with pytest.raises(DataQualityError):
        parse_number(pd.Series(["12", "abc"], name="x"))


def test_removes_repeated_header_and_total_rows(tmp_path):
    df, report = clean_csv(
        tmp_path,
        "SO-1,North,Mouse,2,29.50,,2026-01-01\n"
        + HEADER
        + "SO-2,South,Mouse,1,29.50,,2026-01-02\n"
        "TOTAL,,,3,,0,\n",
    )
    assert df["order_id"].tolist() == ["SO-1", "SO-2"]
    assert report["non_order_rows_removed"] == 2


def test_removes_exact_duplicates(tmp_path):
    line = "SO-1,North,Mouse,2,29.50,,2026-01-01\n"
    df, report = clean_csv(tmp_path, line + line)
    assert len(df) == 1
    assert report["duplicate_rows_removed"] == 1


def test_conflicting_duplicate_order_id_fails(tmp_path):
    with pytest.raises(DataQualityError):
        clean_csv(
            tmp_path,
            "SO-1,North,Mouse,2,29.50,,2026-01-01\n"
            "SO-1,North,Mouse,3,29.50,,2026-01-01\n",
        )


def test_normalises_region(tmp_path):
    df, report = clean_csv(
        tmp_path,
        "SO-1, South,Mouse,1,29.50,,2026-01-01\n"
        "SO-2,EAST,Mouse,1,29.50,,2026-01-01\n"
        "SO-3,west  ,Mouse,1,29.50,,2026-01-01\n"
        "SO-4,North,Mouse,1,29.50,,2026-01-01\n",
    )
    assert df["region"].tolist() == ["South", "East", "West", "North"]
    assert report["region_normalised"] == 3


def test_fills_missing_unit_price_from_product(tmp_path):
    df, report = clean_csv(
        tmp_path,
        "SO-1,North,Keyboard,2,89.00,,2026-01-01\n"
        "SO-2,North,Keyboard,37,,164.65,2026-01-02\n",
    )
    assert df["unit_price"].tolist() == [89.0, 89.0]
    assert report["unit_price_filled_from_product"] == 1


def test_missing_price_with_unknown_product_fails(tmp_path):
    with pytest.raises(DataQualityError):
        clean_csv(tmp_path, "SO-1,North,Keyboard,2,,,2026-01-01\n")


def test_product_with_two_prices_fails(tmp_path):
    with pytest.raises(DataQualityError):
        clean_csv(
            tmp_path,
            "SO-1,North,Keyboard,2,89.00,,2026-01-01\n"
            "SO-2,North,Keyboard,2,99.00,,2026-01-01\n"
            "SO-3,North,Keyboard,2,,,2026-01-01\n",
        )


def test_types_after_cleaning(tmp_path):
    df, report = clean_csv(tmp_path, 'SO-1,North,Mouse,1 200,"29,50",,2026-01-01\n')
    assert df["quantity"].dtype == "int64"
    assert df["unit_price"].dtype == "float64"
    assert df["discount"].tolist() == [0.0]
    assert df["order_date"].dtype.kind == "M"
    assert df.loc[0, "quantity"] == 1200
    assert df.loc[0, "unit_price"] == 29.5
    assert report["large_quantity_kept"] == 1


def test_negative_quantity_is_kept(tmp_path):
    df, report = clean_csv(tmp_path, "SO-1,North,Mouse,-2,29.50,,2026-01-01\n")
    assert df["quantity"].tolist() == [-2]
    assert report["negative_quantity_kept_as_return"] == 1


def test_revenue_and_summary(tmp_path):
    df, _ = clean_csv(
        tmp_path,
        "SO-1,North,Mouse,2,29.50,5.90,2026-01-01\n"
        "SO-2,north,Mouse,-1,29.50,,2026-01-02\n"
        "SO-3,South,Keyboard,3,89.00,,2026-01-03\n",
    )
    with_revenue = pipeline.add_revenue(df)
    assert with_revenue["revenue"].round(2).tolist() == [53.10, -29.50, 267.00]
    summary = revenue_by_region(with_revenue)
    assert summary.to_dict("records") == [
        {"region": "North", "revenue": 23.60},
        {"region": "South", "revenue": 267.00},
    ]


def test_run_on_real_file(tmp_path):
    output = tmp_path / "revenue_by_region.csv"
    run(output_path=output)
    written = pd.read_csv(output)
    assert written["region"].tolist() == ["Central", "East", "North", "South", "West"]
    assert written["revenue"].tolist() == [
        515824.67,
        442219.91,
        665897.52,
        504036.04,
        442268.89,
    ]


def test_real_file_report():
    _, report = clean(load_raw(pipeline.INPUT_PATH))
    assert report == {
        "non_order_rows_removed": 2,
        "duplicate_rows_removed": 5,
        "region_normalised": 15,
        "quantity_reformatted": 4,
        "unit_price_reformatted": 7,
        "discount_reformatted": 0,
        "unit_price_filled_from_product": 4,
        "discount_empty_set_to_zero": 959,
        "negative_quantity_kept_as_return": 6,
        "large_quantity_kept": 4,
    }


def test_committed_output_matches_pipeline(tmp_path):
    output = tmp_path / "revenue_by_region.csv"
    run(output_path=output)
    assert output.read_text() == pipeline.OUTPUT_PATH.read_text()


def test_unknown_region_fails(tmp_path):
    with pytest.raises(DataQualityError, match="Nrth"):
        clean_csv(tmp_path, "SO-1,Nrth,Mouse,1,29.50,,2026-01-01\n")


def test_unexpected_columns_fail(tmp_path):
    path = tmp_path / "sales.csv"
    path.write_text("Order ID,Region\nSO-1,North\n")
    with pytest.raises(DataQualityError, match="Unexpected columns"):
        load_raw(path)
