from io import BytesIO
import json

import pandas as pd
import pytest
from docx import Document
from reportlab.pdfgen import canvas

from src.ai_analyst import answer_question
from src.data_cleaning import clean_dataframe
from src.data_loader import load_dataframe, load_dataframes


def _build_pdf_bytes(lines: list[str]) -> bytes:
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    y = 750
    for line in lines:
        pdf.drawString(72, y, line)
        y -= 20
    pdf.save()
    return buffer.getvalue()


def _build_docx_bytes(paragraphs: list[str], table_rows: list[list[str]] | None = None) -> bytes:
    doc = Document()
    for text in paragraphs:
        doc.add_paragraph(text)
    if table_rows:
        table = doc.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for r_idx, row in enumerate(table_rows):
            for c_idx, val in enumerate(row):
                table.cell(r_idx, c_idx).text = val
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def test_multiple_csv_files_are_combined_for_analysis():
    dataframe = load_dataframes(
        [
            (b"Sales Amount,State\n100,NY\n", "north.csv"),
            (b"Revenue,State\n50,CA\n", "south.csv"),
        ]
    )
    cleaned, _ = clean_dataframe(dataframe)

    response = answer_question("What was the total revenue?", cleaned)

    assert response["result"].iloc[0]["total_revenue"] == 150
    assert set(cleaned["source_file"]) == {"north.csv", "south.csv"}


def test_single_file_does_not_add_a_source_column():
    dataframe = load_dataframes([(b"Revenue\n100\n", "sales.csv")])

    assert list(dataframe.columns) == ["revenue"]


def test_load_structured_formats_json_jsonl_tsv_parquet_xml_html():
    json_bytes = json.dumps([{"Revenue": 120, "Region": "East"}]).encode("utf-8")
    jsonl_bytes = b'{"Revenue": 80, "Region": "West"}\n{"Revenue": 20, "Region": "West"}\n'
    tsv_bytes = b"Revenue\tRegion\n40\tNorth\n"
    parquet_buf = BytesIO()
    pd.DataFrame({"Revenue": [60], "Region": ["South"]}).to_parquet(parquet_buf, index=False)
    xml_bytes = b"<records><record><Revenue>10</Revenue><Region>Central</Region></record></records>"
    html_bytes = b"<table><tr><th>Revenue</th><th>Region</th></tr><tr><td>15</td><td>Metro</td></tr></table>"

    combined = load_dataframes(
        [
            (json_bytes, "a.json"),
            (jsonl_bytes, "b.jsonl"),
            (tsv_bytes, "c.tsv"),
            (parquet_buf.getvalue(), "d.parquet"),
            (xml_bytes, "e.xml"),
            (html_bytes, "f.html"),
        ]
    )

    assert len(combined) == 7
    assert combined["revenue"].sum() == 345
    assert set(combined["source_file"]) == {"a.json", "b.jsonl", "c.tsv", "d.parquet", "e.xml", "f.html"}


def test_load_unstructured_and_mixed_documents_pdf_docx_txt_md():
    pdf_bytes = _build_pdf_bytes(["Quarterly revenue summary", "Total sales grew in Q4."])
    docx_bytes = _build_docx_bytes(
        ["Executive memo on customer retention."],
        table_rows=[["Region", "Status"], ["North", "Growing"]],
    )
    txt_bytes = b"First operational note.\n\nSecond operational note."
    md_bytes = b"# Summary\n\nKey takeaway from markdown."
    csv_bytes = b"Revenue,Region\n200,APAC\n"

    combined = load_dataframes(
        [
            (pdf_bytes, "report.pdf"),
            (docx_bytes, "memo.docx"),
            (txt_bytes, "notes.txt"),
            (md_bytes, "summary.md"),
            (csv_bytes, "metrics.csv"),
        ]
    )

    assert set(combined["source_file"]) == {"report.pdf", "memo.docx", "notes.txt", "summary.md", "metrics.csv"}
    assert "content" in combined.columns
    assert "word_count" in combined.columns
    assert "revenue" in combined.columns


def test_multi_sheet_excel_retains_sheet_provenance():
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame({"Revenue": [100]}).to_excel(writer, sheet_name="Q1", index=False)
        pd.DataFrame({"Revenue": [150]}).to_excel(writer, sheet_name="Q2", index=False)

    df = load_dataframe(buf.getvalue(), "annual.xlsx")

    assert len(df) == 2
    assert df["revenue"].sum() == 250
    assert set(df["source_sheet"]) == {"Q1", "Q2"}


def test_unsupported_extension_raises_value_error():
    with pytest.raises(ValueError, match="Unsupported file type"):
        load_dataframe(b"binary", "archive.zip")
