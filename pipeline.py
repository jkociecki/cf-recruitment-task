import logging
from pathlib import Path

import pandas as pd

from solution import add_virtual_column

logger = logging.getLogger("pipeline")

BASE_DIR = Path(__file__).parent
INPUT_PATH = BASE_DIR / "sales.csv"
OUTPUT_PATH = BASE_DIR / "revenue_by_region.csv"

COLUMN_NAMES = {
    "Order ID": "order_id",
    "Region": "region",
    "Product": "product",
    "Quantity ": "quantity",
    "Unit Price": "unit_price",
    "Discount": "discount",
    "Order Date": "order_date",
}
NUMBER_COLUMNS = ["quantity", "unit_price", "discount"]
REGIONS = {"North", "South", "East", "West", "Central"}
ORDER_ID_PREFIX = "SO-"
LARGE_QUANTITY = 1000
REVENUE_ROLE = "quantity * unit_price - discount"


class DataQualityError(ValueError):
    """The data has a problem that the pipeline does not know how to fix."""


def load_raw(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    if set(df.columns) != set(COLUMN_NAMES):
        raise DataQualityError(f"Unexpected columns: {list(df.columns)}")
    return df.rename(columns=COLUMN_NAMES)


def drop_non_order_rows(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    is_order = df["order_id"].str.startswith(ORDER_ID_PREFIX)
    return df[is_order], int((~is_order).sum())


def drop_duplicates(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    deduplicated = df.drop_duplicates()
    if deduplicated["order_id"].duplicated().any():
        raise DataQualityError("Same order ID with different values")
    return deduplicated, len(df) - len(deduplicated)


def normalise_regions(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    region = df["region"].str.strip().str.title()
    unknown = set(region) - REGIONS
    if unknown:
        raise DataQualityError(f"Unknown regions: {unknown}")
    return df.assign(region=region), int((region != df["region"]).sum())


def parse_number(values: pd.Series) -> pd.Series:
    text = values.str.replace(r"\s", "", regex=True).str.replace(",", ".")
    numbers = pd.to_numeric(text.replace("", None), errors="coerce")
    invalid = numbers.isna() & (text != "")
    if invalid.any():
        raise DataQualityError(
            f"Not a number in {values.name!r}: {values[invalid].tolist()}"
        )
    return numbers


def parse_number_column(df: pd.DataFrame, column: str) -> tuple[pd.DataFrame, int]:
    text = df[column].str.strip()
    reformatted = text.str.contains(" ") | text.str.contains(",")
    return df.assign(**{column: parse_number(df[column])}), int(reformatted.sum())


def fill_missing_prices(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    prices = df.dropna(subset=["unit_price"]).groupby("product")["unit_price"]
    if (prices.nunique() > 1).any():
        raise DataQualityError("A product has more than one unit price")
    missing = df["unit_price"].isna()
    filled = df["unit_price"].fillna(df["product"].map(prices.first()))
    if filled.isna().any():
        raise DataQualityError("Missing unit price for a product with no known price")
    return df.assign(unit_price=filled), int(missing.sum())


def fill_missing_discounts(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    return df.assign(discount=df["discount"].fillna(0.0)), int(
        df["discount"].isna().sum()
    )


def set_types(df: pd.DataFrame) -> pd.DataFrame:
    if (df["quantity"] % 1 != 0).any():
        raise DataQualityError("Quantity must be a whole number")
    return df.astype(
        {"quantity": "int64", "unit_price": "float64", "discount": "float64"}
    ).assign(order_date=pd.to_datetime(df["order_date"], format="%Y-%m-%d"))


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    report = {}
    df, report["non_order_rows_removed"] = drop_non_order_rows(raw)
    df, report["duplicate_rows_removed"] = drop_duplicates(df)
    df, report["region_normalised"] = normalise_regions(df)
    for column in NUMBER_COLUMNS:
        df, report[f"{column}_reformatted"] = parse_number_column(df, column)
    df, report["unit_price_filled_from_product"] = fill_missing_prices(df)
    df, report["discount_empty_set_to_zero"] = fill_missing_discounts(df)
    df = set_types(df)

    report["negative_quantity_kept_as_return"] = int((df["quantity"] < 0).sum())
    report["large_quantity_kept"] = int((df["quantity"] > LARGE_QUANTITY).sum())

    return df.reset_index(drop=True), report


def add_revenue(df: pd.DataFrame) -> pd.DataFrame:
    result = add_virtual_column(df, REVENUE_ROLE, "revenue")
    if result.empty:
        raise DataQualityError(f"Could not compute {REVENUE_ROLE!r}")
    return result


def revenue_by_region(df: pd.DataFrame) -> pd.DataFrame:
    return df.groupby("region", as_index=False)["revenue"].sum().round({"revenue": 2})


def run(input_path: Path = INPUT_PATH, output_path: Path = OUTPUT_PATH) -> pd.DataFrame:
    raw = load_raw(input_path)
    sales, report = clean(raw)

    logger.info("Read %d rows, %d order lines after cleaning", len(raw), len(sales))
    for problem, rows in report.items():
        logger.info("  %-34s %d", problem, rows)

    summary = revenue_by_region(add_revenue(sales))
    summary.to_csv(output_path, index=False, float_format="%.2f")
    logger.info("Wrote %s", output_path)
    return summary


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print(run().to_string(index=False))
