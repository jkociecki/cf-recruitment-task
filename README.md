# Virtual columns in a pandas DataFrame

- `solution.py`: `add_virtual_column(df, role, new_column)` adds a column computed from an expression such as `quantity * unit_price - discount`.
- `pipeline.py`: cleans `sales.csv`, adds a `revenue` column with `add_virtual_column` and writes `revenue_by_region.csv`.
- `test_virtual_column.py`: the sample tests from the task, unchanged.
- `tests/`: my tests for the function (`test_solution.py`) and the pipeline (`test_pipeline.py`).

## Setup

The project uses [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
uv sync
```

## Run the pipeline

```bash
uv run python pipeline.py
```

It logs how many rows each cleaning step changed and writes `revenue_by_region.csv`:

| region  | revenue   |
| --- | --- |
| Central | 515824.67 |
| East    | 442219.91 |
| North   | 665897.52 |
| South   | 504036.04 |
| West    | 442268.89 |

## Run the tests

```bash
uv run pytest
```

This runs the sample tests and everything in `tests/`.

## `add_virtual_column`

- `role` is an arithmetic expression on column labels, for example `(quantity + bonus) * unit_price ** 2 - discount`. It supports:
  - `+`, `-`, `*` and `**` (power),
  - parentheses,
  - a minus in front of a label or bracket (`-discount`),
  - number constants (`quantity * 2`, `price ** 0.5`).
- Precedence is the usual one: `**` first (right to left, so `a ** b ** c` is `a ** (b ** c)`), then unary minus, then `*`, then `+` and `-` (left to right).
- Spaces, tabs and new lines around labels and operators are ignored.
- How it works: `ast.parse` from the standard library turns `role` into a syntax tree, and the function walks that tree itself. Only the node types above are allowed (binary `+ - * **`, unary `-`, column names, numbers). Anything else, such as a function call, an attribute, a comparison or another operator, makes the whole role invalid. Nothing is passed to `eval`, so `role` cannot run code.
- The function returns a new DataFrame and never changes the one it receives.
- It returns an empty DataFrame when:
  - `new_column` or a label in `role` has a character other than a letter or `_`;
  - `role` is not a valid expression (empty, unbalanced brackets, an operator at the start or end, an unsupported operator such as `/`, `%` or `^`, a function call, text);
  - `role` uses a column that is not in the DataFrame;
  - a column used in `role` is not numeric (for example text);
  - `new_column` already exists in the DataFrame;
  - the calculation itself fails, for example an integer column to a negative power or a number too large for 64 bits.

### Assumptions

- **The example output.** The task example calls `add_virtual_column(..., "total")` but shows a column called `price_total`. I took this as a typo and name the column exactly `new_column`, which is also what the sample tests expect.
- **Letters only.** "Letters" means ASCII letters `A-Z` and `a-z`. Digits are not allowed, as the sample test with `label3` shows.
- **Existing column.** Overwriting a column silently could destroy source data, so a `new_column` that already exists counts as an invalid label and the function returns an empty DataFrame.
- **Non-numeric columns.** Pandas would "add" two text columns by joining the strings. A virtual column is meant to be a calculation, so text columns are rejected.
- **More than the task asks for.** The task needs `+`, `-` and `*` between two columns. I also support longer expressions, parentheses and powers, so that the pipeline can compute revenue in one call (`quantity * unit_price - discount`). Power is written `**` as in Python. `^` is not accepted, because in Python it has a lower priority than `+` and would give wrong results without warning.
- **No division.** The task does not list it, and it raises questions about division by zero, so `/` returns an empty DataFrame.

## Problems found in `sales.csv`

The file has 1507 data rows below the header. After cleaning there are 1500 order lines, one for each order ID from `SO-10001` to `SO-11500`.

All numbers are read as text first, so that nothing is converted before the cleaning code looks at it. The pipeline counts every fix and fails with a clear error if it finds a problem it does not know how to handle, for example text in a number column or a product with two different prices.

| # | Problem | Rows | How it is handled |
| --- | --- | ---: | --- |
| 1 | Header row repeated in the middle of the file (line 753) | 1 | Removed. It is not an order line. |
| 2 | `TOTAL` summary row at the end | 1 | Removed. It is a sum of the other rows, not an order line. Keeping it would count every quantity and discount twice. |
| 3 | Exact duplicate lines (same order ID and the same values in every column): `SO-10305`, `SO-10822`, `SO-10966`, `SO-11240`, `SO-11405` | 5 | The second copy is removed. An order ID that appears twice with different values would stop the pipeline instead. |
| 4 | Region with extra spaces or another letter case (`" South"`, `"EAST"`, `"west  "`, `"central"`) | 15 | Spaces removed and title case applied. The result must be one of the five known regions (North, South, East, West, Central), otherwise the pipeline stops, so a typo cannot create a sixth region. |
| 5 | Column names with a trailing space (`"Quantity "`) and spaces (`"Unit Price"`) | header | Renamed with an explicit mapping to `snake_case` (`quantity`, `unit_price`). This is also required because `add_virtual_column` only accepts letters and `_`. If the export ever has different column names, the pipeline stops instead of guessing. |
| 6 | Quantity with a space as thousands separator (`"1 762"`) | 4 | Space removed and the value read as `1762`. |
| 7 | Unit price with a decimal comma (`"59,00"`) | 7 | Comma replaced by a dot. |
| 8 | Unit price missing | 4 | Filled with the product's price. Every product has exactly one unit price in the rest of the file, so the price is known. One of these rows (`SO-11477`, 37 keyboards) has a discount of 164.65, which is exactly 5% of 37 × 89.00, so the filled price is consistent with the data. |
| 9 | Discount empty | 959 | Set to `0`, as the task says an empty discount means no discount. |
| 10 | Negative quantity (`-2` to `-5`) | 6 | Kept. See the assumptions below. |
| 11 | Very large quantity (1371 to 1762, while all other lines have 1 to 40) | 4 | Kept. See the assumptions below. |

No row is dropped except the repeated header, the `TOTAL` row and the five exact duplicates.

I also checked these and found no problems: order dates are all valid `YYYY-MM-DD` dates between 2026-01-02 and 2026-09-29, product names are consistent, and no discount is larger than the gross value of its line.

### Assumptions about the data

- **Revenue** = `quantity * unit_price - discount`, with the discount as an amount for the whole line, as the task describes.
- **Negative quantities are returns.** These six lines are kept and give negative revenue (−913.00 in total). There is nothing in the file that marks them as errors, and dropping or flipping them would change the data without evidence. If they are typos, the fix is to take the absolute value. This would raise total revenue by 1,826.00.
- **The four large quantities are real bulk orders.** `"1 762"` is a normal way to write 1762 with a space as thousands separator, so I read it literally. These four lines are far outside the usual 1–40 range and add 324,349.00 to total revenue (North 206,815.00, South 36,645.00, Central 80,889.00). That is about 13% of the total, so they should be confirmed with the data owner. The pipeline reports them under `large_quantity_kept`.
- **Duplicates are export errors.** The five pairs are identical in every column, including the order ID, so they are one order line exported twice, not two orders.
- **The `TOTAL` row is not used to check the result.** Its quantity (37150) and discount (65924.67) are the sums of all rows in the raw file, including duplicates, so it confirms the file was exported this way but is not a valid check of the cleaned data.
- **Rounding.** Revenue is summed as floating point numbers and rounded to 2 decimal places only in the output file.
