"""Descriptive analysis tables and Plotly figures."""

from __future__ import annotations

import pandas as pd


def numeric_columns(dataframe: pd.DataFrame) -> list[str]:
    """Return numeric fields that can be used as measures."""
    return list(dataframe.select_dtypes(include="number").columns)


def date_columns(dataframe: pd.DataFrame) -> list[str]:
    """Return columns containing date-like values, regardless of their heading."""
    from .data_profiling import _looks_like_date

    return [
        str(column)
        for column, series in dataframe.items()
        if _looks_like_date(series)
    ]


def monthly_revenue(dataframe: pd.DataFrame) -> pd.DataFrame:
    date_column = next((column for column in date_columns(dataframe) if column in {"date", "invoice_date", "order_date"}), None)
    if not date_column or "revenue" not in dataframe:
        return pd.DataFrame(columns=["period", "revenue"])
    return time_series_summary(dataframe, date_column, "revenue")


def grouped_summary(
    dataframe: pd.DataFrame,
    dimension: str,
    measure: str | None = None,
) -> pd.DataFrame:
    """Summarize any measure by a selected categorical field, or count rows."""
    if dimension not in dataframe:
        return pd.DataFrame()
    if measure is None:
        measure = "revenue" if "revenue" in dataframe else None
    if measure is not None and measure not in numeric_columns(dataframe):
        return pd.DataFrame()
    if measure is None:
        return (
            dataframe.groupby(dimension, dropna=False)
            .size()
            .rename("records")
            .sort_values(ascending=False)
            .reset_index()
        )
    return (
        dataframe.groupby(dimension, dropna=False)[measure]
        .sum()
        .sort_values(ascending=False)
        .rename(measure)
        .reset_index()
    )


def time_series_summary(
    dataframe: pd.DataFrame,
    date_column: str,
    measure: str,
    frequency: str = "M",
) -> pd.DataFrame:
    """Aggregate a numeric measure by a selected date field and period."""
    if date_column not in dataframe or measure not in numeric_columns(dataframe):
        return pd.DataFrame(columns=["period", measure])
    dates = pd.to_datetime(dataframe[date_column], errors="coerce", format="mixed")
    values = dataframe[measure]
    valid = dates.notna() & values.notna()
    if not valid.any():
        return pd.DataFrame(columns=["period", measure])
    periods = dates.loc[valid].dt.to_period(frequency).astype(str)
    return (
        pd.DataFrame({"period": periods, measure: values.loc[valid]})
        .groupby("period", as_index=False)[measure]
        .sum()
    )


def trend_figure(
    dataframe: pd.DataFrame,
    date_column: str,
    measure: str,
    frequency: str = "M",
):
    import plotly.express as px

    summary = time_series_summary(dataframe, date_column, measure, frequency)
    return px.line(
        summary,
        x="period",
        y=measure,
        markers=True,
        title=f"{measure} over time",
    )


def revenue_trend_figure(dataframe: pd.DataFrame):
    dates = date_columns(dataframe)
    if not dates or "revenue" not in dataframe:
        return trend_figure(dataframe, "date", "revenue")
    return trend_figure(dataframe, dates[0], "revenue")
