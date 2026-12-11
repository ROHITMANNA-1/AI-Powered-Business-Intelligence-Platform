"""Evidence-backed descriptive insight generation for arbitrary datasets."""

from __future__ import annotations

import pandas as pd

from .data_profiling import profile_dataframe
from .eda import date_columns, grouped_summary, numeric_columns, time_series_summary


def generate_insights(dataframe: pd.DataFrame) -> list[dict[str, str]]:
    profiles = profile_dataframe(dataframe)["column_profiles"]
    roles = {item["column"]: item["role"] for item in profiles}
    measures = [
        column for column in numeric_columns(dataframe)
        if roles.get(column) == "numeric"
    ]
    dimensions = [
        item["column"] for item in profiles
        if item["role"] == "categorical"
        and 1 < item["distinct"] <= min(50, max(2, len(dataframe) // 2))
    ]
    dates = date_columns(dataframe)
    insights: list[dict[str, str]] = []

    if measures:
        measure = measures[0]
        values = dataframe[measure].dropna()
        if not values.empty:
            insights.append({
                "title": f"{measure} overview",
                "supporting_metric": (
                    f"Total: {values.sum():,.2f}; average: {values.mean():,.2f}; "
                    f"range: {values.min():,.2f} to {values.max():,.2f}"
                ),
                "comparison": f"{len(values):,} non-missing values",
                "interpretation": (
                    f"These summary statistics describe the observed values in {measure}."
                ),
                "next_step": (
                    "Compare this field across available categories or dates to inspect "
                    "how its distribution varies."
                ),
            })

        if dimensions:
            dimension = dimensions[0]
            summary = grouped_summary(dataframe, dimension, measure)
            if not summary.empty:
                top = summary.iloc[0]
                insights.append({
                    "title": f"{measure} by {dimension}",
                    "supporting_metric": f"{top[dimension]}: {top[measure]:,.2f}",
                    "comparison": f"Compared across {len(summary)} observed {dimension} values",
                    "interpretation": (
                        f"This group has the highest observed sum of {measure}."
                    ),
                    "next_step": (
                        "Review the other groups and underlying records before drawing "
                        "conclusions."
                    ),
                })

        if dates:
            summary = time_series_summary(dataframe, dates[0], measure)
            if len(summary) >= 2:
                previous = float(summary.iloc[-2][measure])
                latest = float(summary.iloc[-1][measure])
                change = latest - previous
                direction = "increased" if change >= 0 else "decreased"
                insights.append({
                    "title": f"{measure} over time",
                    "supporting_metric": f"Change: {change:,.2f}",
                    "comparison": (
                        f"{summary.iloc[-2]['period']} to {summary.iloc[-1]['period']}"
                    ),
                    "interpretation": (
                        f"{measure} {direction} between the two latest observed periods."
                    ),
                    "next_step": (
                        "Inspect the underlying records and relevant groups before "
                        "attributing a reason for the change."
                    ),
                })
    elif dimensions:
        dimension = dimensions[0]
        summary = grouped_summary(dataframe, dimension)
        if not summary.empty:
            top = summary.iloc[0]
            insights.append({
                "title": f"Most common {dimension}",
                "supporting_metric": f"{top[dimension]}: {int(top['records']):,} records",
                "comparison": f"Compared across {len(summary)} observed {dimension} values",
                "interpretation": "This is the most frequent observed category.",
                "next_step": "Review the category distribution and any related fields.",
            })

    return insights
