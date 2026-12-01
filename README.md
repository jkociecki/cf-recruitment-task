# Virtual columns in a pandas DataFrame

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
uv sync                       # install dependencies
uv run python pipeline.py     # write revenue_by_region.csv
uv run pytest                 # run all tests
```

## Assumptions

- `role` may use more than two columns, `**`, parentheses and numbers, e.g. `(a + b) * c ** 2`. It is parsed with `ast`, so it cannot run code.
- An empty DataFrame is returned when `new_column` already exists or any column used in `role` is not numeric.
- The task example names the new column `price_total` instead of `total`. I treat that as a typo.

## Problems found in `sales.csv`

| Problem | Rows | Handling |
| --- | ---: | --- |
| Repeated header row (line 753) | 1 | Removed |
| `TOTAL` row at the end | 1 | Removed |
| Exact duplicate lines | 5 | Second copy removed |
| Region with extra spaces or wrong case (`" South"`, `"EAST"`) | 15 | Stripped and title-cased |
| Quantity with a thousands space (`"1 762"`) | 4 | Read as `1762` |
| Unit price with a decimal comma (`"59,00"`) | 7 | Read as `59.00` |
| Unit price missing | 4 | Filled with the product's price (each product has one price) |
| Discount empty | 959 | Set to `0` |
| Negative quantity | 6 | Kept as returns (-913.00 revenue) |
| Quantity over 1000 (all others are 1 to 40) | 4 | Kept as bulk orders. They add 324,349.00 (13% of revenue), so worth checking with the data owner |
