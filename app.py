"""AI Analyst Streamlit entry point."""

import streamlit as st
from dotenv import load_dotenv
from pathlib import Path

from src.ai_analyst import answer_question
from src.data_cleaning import clean_dataframe
from src.data_loader import SUPPORTED_UPLOAD_TYPES, load_dataframes
from src.data_profiling import profile_dataframe
from src.eda import date_columns, grouped_summary, time_series_summary, trend_figure
from src.insight_engine import generate_insights
from src.kpis import calculate_kpis
from src.report_generator import build_markdown_report, build_pdf_report
from src.schema import detect_schema

load_dotenv()
PROJECT_ROOT = Path(__file__).resolve().parent


st.set_page_config(
    page_title="AI Analyst",
    page_icon=":bar_chart:",
    layout="wide",
)

st.title("AI Analyst")
st.caption("AI-powered descriptive and diagnostic business intelligence")

with st.sidebar:
    st.header("Data source")
    st.write(
        "Upload one or more documents at once: CSV, TSV, Excel, Parquet, JSON, XML, HTML, PDF, Word (.docx), or text/Markdown."
    )

starter_path = PROJECT_ROOT / "data" / "raw" / "uci-online-retail" / "Online Retail.xlsx"
use_starter = st.checkbox("Load the optional UCI Online Retail demo dataset", value=False)
uploaded_files = st.file_uploader(
    "Upload one or more documents",
    type=SUPPORTED_UPLOAD_TYPES,
    accept_multiple_files=True,
    help="Select multiple files of any supported format (spreadsheets, PDF, Word, JSON, Parquet, text, etc.) to combine them for analysis.",
)
if uploaded_files:
    st.caption(
        f"{len(uploaded_files)} file(s) selected. Their contents will be combined for analysis."
    )
    with st.expander("Selected files"):
        for uploaded_file in uploaded_files:
            st.write(f"- {uploaded_file.name} ({uploaded_file.size / 1024:.1f} KB)")
if not uploaded_files and not use_starter:
    st.info(
        "Upload one or more documents (CSV, Excel, PDF, Word, JSON, Parquet, XML, HTML, TXT, Markdown) to begin. Analysis adapts automatically to the extracted structure."
    )
    st.stop()

try:
    source_files = (
        ((starter_path.read_bytes(), starter_path.name),)
        if use_starter and not uploaded_files
        else tuple((uploaded_file.getvalue(), uploaded_file.name) for uploaded_file in uploaded_files)
    )
except Exception as error:
    st.error(f"Could not load the file: {error}")
    st.stop()

@st.cache_data(show_spinner="Preparing documents...", ttl=3600, max_entries=16)
def prepare_dataset(source_files: tuple[tuple[bytes, str], ...], remove_duplicates: bool, remove_cancelled: bool, fill_numeric_missing: bool):
    raw = load_dataframes(list(source_files))
    return clean_dataframe(
        raw,
        remove_duplicates=remove_duplicates,
        remove_cancelled=remove_cancelled,
        fill_numeric_missing=fill_numeric_missing,
    )


with st.sidebar:
    remove_duplicates = st.checkbox("Remove duplicate rows", value=True)
    remove_cancelled = st.checkbox(
        "Remove C-prefixed invoice IDs (retail-style cancellations)",
        value=False,
    )
    fill_numeric_missing = st.checkbox("Fill missing numeric values with median", value=False)

try:
    dataframe, cleaning_report = prepare_dataset(
        source_files,
        remove_duplicates,
        remove_cancelled,
        fill_numeric_missing,
    )
except Exception as error:
    st.error(f"Could not process the uploaded document(s): {error}")
    st.stop()
profile = profile_dataframe(dataframe)
kpis = calculate_kpis(dataframe)
column_profiles = profile["column_profiles"]
numeric_fields = [
    item["column"] for item in column_profiles if item["role"] == "numeric"
]
categorical_fields = [
    item["column"] for item in column_profiles
    if item["role"] == "categorical"
    and 1 < item["distinct"] <= min(100, max(2, len(dataframe) // 2))
]
date_fields = date_columns(dataframe)

source_names = ", ".join(filename for _, filename in source_files)
st.caption(f"Loaded {len(dataframe):,} cleaned rows from {len(source_files)} file(s): {source_names}")
detected_schema = detect_schema(list(dataframe.columns))
with st.expander("Detected dataset fields"):
    st.write("The analyst maps recognized headings to internal metrics and keeps other headings available for exploration.")
    st.json(detected_schema)
tabs = st.tabs(["Overview", "Data quality", "Explore", "AI analyst", "Insights", "Report"])

with tabs[0]:
    st.subheader("Automatically evaluated dataset shape")
    cards = [
        ("Rows", profile["rows"]),
        ("Columns", profile["columns"]),
        ("Numeric fields", len(numeric_fields)),
        ("Categorical fields", len(categorical_fields)),
        ("Date fields", len(date_fields)),
    ]
    columns = st.columns(len(cards))
    for column, (label, value) in zip(columns, cards):
        column.metric(label, f"{value:,}")
    st.subheader("Numeric field summaries")
    if profile["numeric_summary"].empty:
        st.info("No numeric fields were detected in this dataset.")
    else:
        st.dataframe(profile["numeric_summary"], width="stretch", hide_index=True)

    with st.expander("Preview combined data (first 100 rows)"):
        st.dataframe(dataframe.head(100), width="stretch", hide_index=True)

    recognized_metrics = [
        ("Total revenue", kpis["total_revenue"]),
        ("Total profit", kpis["total_profit"]),
        ("Orders", kpis["orders"]),
        ("Customers", kpis["customers"]),
        ("Average discount", kpis["average_discount"]),
    ]
    recognized_metrics = [(label, value) for label, value in recognized_metrics if value is not None]
    if recognized_metrics:
        st.subheader("Recognized business metrics")
        columns = st.columns(len(recognized_metrics))
        for column, (label, value) in zip(columns, recognized_metrics):
            column.metric(label, f"{value:,.2f}")

with tabs[1]:
    st.subheader("Data quality and cleaning summary")
    st.write(f"Rows: {profile['rows']:,} | Columns: {profile['columns']:,} | Duplicate rows remaining: {profile['duplicate_rows']:,}")
    st.dataframe(
        profile["column_profiles"],
        width="stretch",
        hide_index=True,
        column_config={"column": "Field", "dtype": "Data type", "role": "Inferred role"},
    )
    st.write("Issues detected:")
    for issue in profile["quality_issues"] or ["No configured quality issues detected."]:
        st.write(f"- {issue}")
    st.write("Cleaning changes:")
    st.write(f"- Duplicate rows removed: {cleaning_report.duplicate_rows_removed:,}")
    st.write(f"- Cancelled rows removed: {cleaning_report.cancelled_rows_removed:,}")
    st.write(f"- Missing numeric values filled: {cleaning_report.missing_values_filled:,}")
    st.download_button("Download cleaned CSV", dataframe.to_csv(index=False).encode("utf-8"), "cleaned_data.csv", "text/csv")

with tabs[2]:
    st.subheader("Explore detected fields")
    if numeric_fields:
        measure = st.selectbox("Numeric field to analyze", numeric_fields)
        if categorical_fields:
            dimension = st.selectbox("Group by category", categorical_fields)
            summary = grouped_summary(dataframe, dimension, measure)
            st.dataframe(summary, width="stretch", hide_index=True)
            st.bar_chart(summary, x=dimension, y=measure)
        else:
            st.info("No suitable categorical field was detected for a group comparison.")
        if date_fields:
            date_column = st.selectbox("Date field for trend", date_fields)
            frequency = st.selectbox(
                "Trend period",
                options=["D", "W", "M", "Q", "Y"],
                format_func=lambda value: {
                    "D": "Day", "W": "Week", "M": "Month", "Q": "Quarter", "Y": "Year"
                }[value],
            )
            trend = time_series_summary(dataframe, date_column, measure, frequency)
            if not trend.empty:
                st.plotly_chart(
                    trend_figure(dataframe, date_column, measure, frequency),
                    width="stretch",
                )
            else:
                st.info("No valid date and numeric values overlap for a trend.")
    elif categorical_fields:
        dimension = st.selectbox("Category to summarize", categorical_fields)
        st.dataframe(grouped_summary(dataframe, dimension), width="stretch", hide_index=True)
    else:
        st.info("No numeric or categorical fields were detected for exploratory analysis.")

with tabs[3]:
    st.subheader("Ask the AI analyst")
    question = st.text_input("Business question", placeholder="What was the total revenue?")
    if st.button("Analyze question", type="primary") and question:
        try:
            response = answer_question(question, dataframe)
            st.subheader("Answer")
            st.success(response["answer"])
            st.code(response["sql"], language="sql")
            st.dataframe(response["result"], width="stretch", hide_index=True)
        except Exception as error:
            st.warning(f"The analyst could not answer this question: {error}")

with tabs[4]:
    st.subheader("Automated business insights")
    for insight in generate_insights(dataframe):
        with st.expander(insight["title"], expanded=True):
            st.write(f"**Supporting metric:** {insight['supporting_metric']}")
            st.write(f"**Comparison:** {insight['comparison']}")
            st.write(f"**Interpretation:** {insight['interpretation']}")
            st.write(f"**Further investigation:** {insight['next_step']}")

with tabs[5]:
    st.subheader("Download analytical report")
    insights = generate_insights(dataframe)
    markdown = build_markdown_report(profile, kpis, insights)
    st.download_button("Download Markdown report", markdown, "ai_analyst_report.md", "text/markdown")
    st.download_button("Download PDF report", build_pdf_report(markdown), "ai_analyst_report.pdf", "application/pdf")
    st.markdown(markdown)
