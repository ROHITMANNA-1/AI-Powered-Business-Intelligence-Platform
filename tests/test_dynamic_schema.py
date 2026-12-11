import pandas as pd

from src.ai_analyst import answer_question
from src.data_cleaning import clean_dataframe
from src.data_loader import normalize_columns
from src.data_profiling import profile_dataframe
from src.eda import date_columns, grouped_summary, time_series_summary
from src.insight_engine import generate_insights
from src.kpis import calculate_kpis
from src.schema import canonicalize_dataframe, detect_schema


def test_nonstandard_headings_are_detected_and_analyzed():
    source = pd.DataFrame(
        {
            "Order Number": ["A-1", "A-2", "A-3"],
            "Sales Amount": [100.0, 50.0, 25.0],
            "Qty": [2, 1, 5],
            "Transaction Date": ["2024-01-01", "2024-02-01", "2024-02-15"],
            "Client": ["C1", "C2", "C1"],
            "State": ["NY", "CA", "NY"],
        }
    )
    normalized = normalize_columns(source)
    canonical, mapping = canonicalize_dataframe(normalized)
    cleaned, _ = clean_dataframe(normalized)

    assert detect_schema(list(normalized.columns))["revenue"] == "sales_amount"
    assert mapping["invoice_no"] == "invoice_no"
    assert {"revenue", "quantity", "date", "customer_id"}.issubset(cleaned.columns)
    assert calculate_kpis(cleaned)["total_revenue"] == 175.0

    response = answer_question("What were sales by state?", cleaned)
    assert "state" in response["sql"]
    assert set(response["result"]["state"]) == {"NY", "CA"}


def test_unfamiliar_dataset_shape_is_profiled_and_analyzed():
    dataframe = pd.DataFrame(
        {
            "Zone": ["East", "West", "East", "West"],
            "Thermometer Reading": [18.0, 23.0, 20.0, 25.0],
            "Recorded At": ["2024-01-03", "2024-01-18", "2024-02-02", "2024-02-19"],
            "Observation Note": ["cool", "warm", "mild", "hot"],
        }
    )
    profile = profile_dataframe(dataframe)
    roles = {item["column"]: item["role"] for item in profile["column_profiles"]}

    assert (profile["rows"], profile["columns"]) == (4, 4)
    assert roles == {
        "Zone": "categorical",
        "Thermometer Reading": "numeric",
        "Recorded At": "date",
        "Observation Note": "categorical",
    }
    assert date_columns(dataframe) == ["Recorded At"]
    assert grouped_summary(dataframe, "Zone", "Thermometer Reading").to_dict("records") == [
        {"Zone": "West", "Thermometer Reading": 48.0},
        {"Zone": "East", "Thermometer Reading": 38.0},
    ]
    assert len(time_series_summary(dataframe, "Recorded At", "Thermometer Reading")) == 2
    insight_titles = {insight["title"] for insight in generate_insights(dataframe)}
    assert "Thermometer Reading overview" in insight_titles
    assert "Thermometer Reading by Zone" in insight_titles
    assert "Thermometer Reading over time" in insight_titles


def test_cost_column_is_not_mistaken_for_selling_price():
    source = normalize_columns(pd.DataFrame({"Quantity": [2], "Unit Cost": [5.0]}))
    canonical, mapping = canonicalize_dataframe(source)

    assert "unit_price" not in canonical
    assert "unit_price" not in mapping
