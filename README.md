# AI Analyst

**Publicly Available App:** [https://rohitmanna-1-ai-powered-business-intelligence-platfo-app-37hjzc.streamlit.app/](https://rohitmanna-1-ai-powered-business-intelligence-platfo-app-37hjzc.streamlit.app/)  
**GitHub Repository:** [ROHITMANNA-1/AI-Powered-Business-Intelligence-Platform](https://github.com/ROHITMANNA-1/AI-Powered-Business-Intelligence-Platform)

AI Analyst is a dataset-adaptive business intelligence application for profiling uploaded documents and tabular data, descriptive analytics, SQL exploration, and evidence-backed reporting. It evaluates each dataset's row and column counts, field types, missing values, numeric measures, categorical dimensions, and date-like values instead of requiring a fixed sample dataset or schema.

## Current status

An optional demo dataset is the [UCI Online Retail dataset](https://archive.ics.uci.edu/dataset/352/online+retail), published under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). It is not loaded by default; upload one or more documents (CSV, Excel, PDF, Word, JSON, Parquet, XML, HTML, TXT, Markdown) for analysis.

The optional demo contains invoice number, stock code, product description, quantity, invoice date, unit price, customer ID, and country. Revenue is derived as `Quantity * UnitPrice`. That source does not contain profit, product category, shipping mode, shipping cost, or delivery date; the application reports those metrics as unavailable rather than inferring them.

## Planned architecture

```text
Streamlit UI
    -> data loading and cleaning
    -> profiling and EDA
    -> SQLAlchemy/MySQL read-only analysis
    -> validated LLM-generated SQL
    -> evidence-backed insight and report generation
```

The application includes upload and cleaning controls, profiling, KPI cards, interactive EDA, conservative natural-language SQL analysis, evidence-backed insights, Markdown/PDF reports, MySQL/SQLite helpers, tests, and a separate Power BI guide. An OpenAI API key enables optional SQL generation; without one, the deterministic analyst remains fully usable offline.

Upload one or more documents at once across any supported format:
- **Tabular & spreadsheets:** CSV, TSV, Excel (`.xlsx`, `.xlsm`, `.xls` with multi-sheet support), Parquet
- **Structured & web:** JSON, JSONL/NDJSON, XML, HTML
- **Documents & text:** PDF, Word (`.docx`), TXT, Markdown (`.md`), Log (`.log`), RST, RTF

Multiple files (even mixed formats) are combined row-wise for shared analysis, with a `source_file` column recording each row's origin. Each upload is profiled from its own shape and field values. Numeric fields, categories, identifiers, text, and date-like values are inferred so exploration and summary insights can adapt to varying row counts, column names, and schemas. Common business headings are additionally mapped to known measures such as revenue, orders, and customers; unsupported metrics are not guessed.

The UCI workbook is downloaded locally under `data/raw/` and excluded from Git. Generate the reproducible processed file with `python scripts/prepare_dataset.py`. Optional MySQL setup and loading commands are in [docs/mysql_setup.md](docs/mysql_setup.md). The Power BI guide provides the complete model and DAX; creating and publishing a `.pbix` file still requires Power BI Desktop.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
streamlit run app.py
```

The app is publicly available at [https://rohitmanna-1-ai-powered-business-intelligence-platfo-app-37hjzc.streamlit.app/](https://rohitmanna-1-ai-powered-business-intelligence-platfo-app-37hjzc.streamlit.app/) (repository: [ROHITMANNA-1/AI-Powered-Business-Intelligence-Platform](https://github.com/ROHITMANNA-1/AI-Powered-Business-Intelligence-Platform)). To deploy your own instance, use [Streamlit Community Cloud](https://share.streamlit.io/deploy?repository=ROHITMANNA-1%2FAI-Powered-Business-Intelligence-Platform&branch=main&mainModule=app.py), select `main` and `app.py`, and click **Deploy**. API keys are optional and should only be provided through Streamlit secrets.

## Implemented modules

- `src/data_loader.py`, `src/data_cleaning.py`, and `src/data_profiling.py`: load, normalize, clean, and profile multi-format documents (CSV, TSV, Excel, Parquet, JSON, XML, HTML, PDF, DOCX, TXT/MD).
- `src/kpis.py` and `src/eda.py`: shared measures, trends, and grouped comparisons.
- `src/database.py`, `src/sql_validator.py`, and `src/query_executor.py`: SQLAlchemy storage and read-only query boundary.
- `src/ai_analyst.py`: validated optional LLM SQL generation with offline fallback and result-grounded explanations.
- `src/insight_engine.py` and `src/report_generator.py`: evidence-backed findings and Markdown/PDF output.
- `scripts/prepare_dataset.py` and `scripts/load_mysql.py`: reproducible local data preparation and MySQL loading.
- `sql/`, `powerbi/`, `docs/`, and `tests/`: database setup, dashboard model, architecture, evaluation, and verification material.

## Testing

Run the test suite with:

```powershell
pytest -q
```

The selected VS Code Python environment should contain all packages from `requirements.txt`. If a terminal session reports missing packages after installation, activate the configured environment in a new terminal before running Streamlit.

## Attribution

Chen, D. (2015). *Online Retail*. UCI Machine Learning Repository. DOI: [10.24432/C5BW33](https://doi.org/10.24432/C5BW33). The dataset is licensed under CC BY 4.0. Follow the license terms and retain attribution when redistributing derived files.
