"""Dataset profiling and data-quality checks."""

from __future__ import annotations

import re
from typing import Any

import pandas as pd


def _looks_like_date(series: pd.Series) -> bool:
    if pd.api.types.is_datetime64_any_dtype(series):
        return True
    if not (pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series)):
        return False

    values = series.dropna().astype(str)
    if values.empty:
        return False
    sample = values.head(1000)
    date_pattern = re.compile(r"\d{1,4}[-/]\d{1,2}[-/]\d{1,4}|\d{4}-\d{2}-\d{2}T")
    date_like = sample.str.contains(date_pattern).mean()
    if date_like < 0.8:
        return False
    parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
    return bool(parsed.notna().mean() >= 0.8)


def _column_role(column: object, series: pd.Series) -> str:
    name = str(column).lower()
    if _looks_like_date(series):
        return "date"
    if any(token in name.split("_") for token in ("id", "identifier", "code", "key")):
        return "identifier"
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numeric"
    distinct = int(series.nunique(dropna=True))
    if distinct <= max(100, len(series) // 2):
        return "categorical"
    return "text"


def profile_dataframe(dataframe: pd.DataFrame) -> dict[str, Any]:
    """Return JSON-friendly structural, missingness, and summary metadata."""
    missing = dataframe.isna().sum()
    numeric = dataframe.select_dtypes(include="number")
    summary = numeric.describe().transpose().reset_index(names="column")
    column_profiles = [
        {
            "column": str(column),
            "dtype": str(series.dtype),
            "role": _column_role(column, series),
            "non_null": int(series.notna().sum()),
            "missing": int(series.isna().sum()),
            "distinct": int(series.nunique(dropna=True)),
        }
        for column, series in dataframe.items()
    ]
    return {
        "rows": int(len(dataframe)),
        "columns": int(len(dataframe.columns)),
        "column_names": list(map(str, dataframe.columns)),
        "dtypes": {str(column): str(dtype) for column, dtype in dataframe.dtypes.items()},
        "column_profiles": column_profiles,
        "missing_values": {str(column): int(value) for column, value in missing.items() if value},
        "duplicate_rows": int(dataframe.duplicated().sum()),
        "numeric_summary": summary,
        "quality_issues": quality_issues(dataframe),
    }


def quality_issues(dataframe: pd.DataFrame) -> list[str]:
    """Identify issues worth reviewing without deciding business policy."""
    issues: list[str] = []
    for column, count in dataframe.isna().sum().items():
        if count:
            issues.append(f"{column}: {int(count):,} missing values")
    duplicates = int(dataframe.duplicated().sum())
    if duplicates:
        issues.append(f"{duplicates:,} duplicate rows")
    if "quantity" in dataframe:
        count = int((pd.to_numeric(dataframe["quantity"], errors="coerce") <= 0).sum())
        if count:
            issues.append(f"quantity: {count:,} non-positive values")
    if "unit_price" in dataframe:
        count = int((pd.to_numeric(dataframe["unit_price"], errors="coerce") <= 0).sum())
        if count:
            issues.append(f"unit_price: {count:,} non-positive values")
    return issues
