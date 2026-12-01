import ast
import operator
import re

import numpy as np
import pandas as pd

LABEL = re.compile(r"[A-Za-z_]+")

BINARY_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Pow: operator.pow,
}


class InvalidRole(ValueError):
    pass


def add_virtual_column(df: pd.DataFrame, role: str, new_column: str) -> pd.DataFrame:
    if not isinstance(role, str) or not isinstance(new_column, str):
        return pd.DataFrame()
    if not LABEL.fullmatch(new_column) or new_column in df.columns:
        return pd.DataFrame()

    try:
        tree = ast.parse(" ".join(role.split()), mode="eval")
        result = _evaluate(tree.body, df)
    except (InvalidRole, SyntaxError, ValueError, ArithmeticError, RecursionError):
        return pd.DataFrame()

    output = df.copy()
    output[new_column] = result
    return output


def _evaluate(node: ast.expr, df: pd.DataFrame):
    if isinstance(node, ast.BinOp) and type(node.op) in BINARY_OPERATORS:
        left = _evaluate(node.left, df)
        right = _evaluate(node.right, df)
        return BINARY_OPERATORS[type(node.op)](left, right)

    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_evaluate(node.operand, df)

    if isinstance(node, ast.Name):
        return _column(node.id, df)

    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return (
            np.int64(node.value)
            if isinstance(node.value, int)
            else np.float64(node.value)
        )

    raise InvalidRole(ast.dump(node))


def _column(label: str, df: pd.DataFrame) -> pd.Series:
    if not LABEL.fullmatch(label) or label not in df.columns:
        raise InvalidRole(label)
    column = df[label]
    if not isinstance(column, pd.Series) or not pd.api.types.is_numeric_dtype(column):
        raise InvalidRole(label)
    return column
