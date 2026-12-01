import pandas as pd
import pytest

from solution import add_virtual_column


@pytest.fixture
def fruits() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "name": ["banana", "apple"],
            "quantity": [10, 3],
            "price": [10, 1],
            "discount": [5, 0],
        }
    )


def test_example_from_task(fruits):
    result = add_virtual_column(
        fruits[["name", "quantity", "price"]], "quantity * price", "total"
    )
    assert result["total"].tolist() == [100, 3]
    assert list(result.columns) == ["name", "quantity", "price", "total"]


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        ("quantity + price", [20, 4]),
        ("quantity - price", [0, 2]),
        ("quantity * price", [100, 3]),
        ("quantity*price", [100, 3]),
        ("\tquantity  *\nprice  ", [100, 3]),
    ],
)
def test_basic_operations(fruits, role, expected):
    assert add_virtual_column(fruits, role, "result")["result"].tolist() == expected


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        ("quantity * price - discount", [95, 3]),
        ("discount + quantity * price", [105, 3]),
        ("quantity - price - discount", [-5, 2]),  # left to right
        ("quantity * price * quantity", [1000, 9]),
        ("quantity", [10, 3]),
    ],
)
def test_longer_expressions_follow_operator_precedence(fruits, role, expected):
    assert add_virtual_column(fruits, role, "result")["result"].tolist() == expected


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        ("(quantity + price) * discount", [100, 0]),
        ("quantity * (price - discount)", [50, 3]),
        ("((quantity))", [10, 3]),
        ("(quantity - (price - discount)) * price", [50, 2]),
    ],
)
def test_parentheses(fruits, role, expected):
    assert add_virtual_column(fruits, role, "result")["result"].tolist() == expected


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        ("quantity ** 2", [100, 9]),
        ("price ** quantity", [10_000_000_000, 1]),
        ("quantity * price ** 2", [1000, 3]),  # power before multiplication
        ("(quantity + discount) ** 2", [225, 9]),
        ("price ** 2 ** 0", [10, 1]),  # right to left: price ** (2 ** 0)
    ],
)
def test_power(fruits, role, expected):
    assert add_virtual_column(fruits, role, "result")["result"].tolist() == expected


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        ("quantity + 2", [12, 5]),
        ("quantity * 0.5", [5.0, 1.5]),
        ("-quantity + price", [0, -2]),
        ("-(quantity - price) ** 2", [0, -4]),  # power before unary minus
    ],
)
def test_constants_and_unary_minus(fruits, role, expected):
    assert add_virtual_column(fruits, role, "result")["result"].tolist() == expected


def test_power_keeps_integer_type(fruits):
    assert (
        add_virtual_column(fruits, "quantity ** 2", "result")["result"].dtype == "int64"
    )


def test_same_column_twice(fruits):
    assert add_virtual_column(fruits, "price * price", "result")["result"].tolist() == [
        100,
        1,
    ]


def test_float_columns():
    df = pd.DataFrame({"a": [1.5, 2.0], "b": [0.5, 0.25]})
    assert add_virtual_column(df, "a * b", "c")["c"].tolist() == [0.75, 0.5]


def test_missing_values_propagate():
    df = pd.DataFrame({"a": [1.0, None], "b": [2.0, 3.0]})
    result = add_virtual_column(df, "a + b", "c")
    assert result["c"].iloc[0] == 3.0
    assert pd.isna(result["c"].iloc[1])


def test_input_dataframe_is_not_modified(fruits):
    before = fruits.copy()
    result = add_virtual_column(fruits, "quantity * price", "total")
    assert "total" in result.columns
    pd.testing.assert_frame_equal(fruits, before)


def test_keeps_index():
    df = pd.DataFrame({"a": [1, 2], "b": [3, 4]}, index=[10, 20])
    assert add_virtual_column(df, "a + b", "c").index.tolist() == [10, 20]


@pytest.mark.parametrize(
    "role",
    [
        "",
        "   ",
        "quantity +",
        "+ quantity",
        "quantity price",
        "quantity + + price",
        "quantity / price",
        "quantity % price",
        "quantity ^ price",  # power is **, not ^
        "(quantity + price",
        "quantity + price)",
        "()",
        "quantity + pr1ce",
        "quantity + price; import os",
        "__import__('os')",
        "abs(quantity)",
        "quantity.sum()",
        "quantity > price",
        "quantity if price else discount",
        "[quantity]",
        "'text'",
        "True + quantity",
        "unknown + price",
        "Quantity + price",  # labels are case sensitive
        "quantity ** -1",  # integers to negative powers are not allowed in numpy
        "9 ** 9 ** 9 ** 9",
        "99999999999999999999999 + quantity",
        "(" * 1000 + "quantity" + ")" * 1000,
    ],
)
def test_invalid_role_returns_empty_dataframe(fruits, role):
    assert add_virtual_column(fruits, role, "result").empty


@pytest.mark.parametrize(
    "new_column", ["", "label3", "new column", "new-column", "żółw", None, 1]
)
def test_invalid_new_column_returns_empty_dataframe(fruits, new_column):
    assert add_virtual_column(fruits, "quantity + price", new_column).empty


def test_existing_new_column_returns_empty_dataframe(fruits):
    assert add_virtual_column(fruits, "quantity + price", "price").empty


def test_column_with_invalid_label_in_dataframe_cannot_be_used():
    df = pd.DataFrame({"col1": [1], "b": [2]})
    assert add_virtual_column(df, "col1 + b", "c").empty


def test_non_numeric_column_returns_empty_dataframe(fruits):
    assert add_virtual_column(fruits, "name + name", "result").empty
    as_text = fruits.astype({"quantity": str})
    assert add_virtual_column(as_text, "quantity * price", "result").empty


def test_duplicated_column_label_returns_empty_dataframe():
    df = pd.DataFrame([[1, 2]], columns=["a", "a"])
    assert add_virtual_column(df, "a + a", "c").empty


@pytest.mark.parametrize("role", [None, 1, ["a", "+", "b"]])
def test_role_that_is_not_text_returns_empty_dataframe(fruits, role):
    assert add_virtual_column(fruits, role, "result").empty
