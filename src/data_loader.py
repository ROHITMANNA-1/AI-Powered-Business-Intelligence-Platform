"""Dataset and multi-format document loading and column normalization utilities."""

from __future__ import annotations

from html.parser import HTMLParser
from io import BytesIO
import json
from pathlib import Path
import re
from typing import BinaryIO
import xml.etree.ElementTree as ET

import pandas as pd

from .schema import canonicalize_dataframe

TABULAR_EXTENSIONS = {".csv", ".tsv", ".xlsx", ".xlsm", ".xls", ".parquet"}
STRUCTURED_EXTENSIONS = {".json", ".jsonl", ".ndjson", ".xml", ".html", ".htm"}
DOCUMENT_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".markdown", ".log", ".rst", ".rtf"}
SUPPORTED_EXTENSIONS = sorted(TABULAR_EXTENSIONS | STRUCTURED_EXTENSIONS | DOCUMENT_EXTENSIONS)
SUPPORTED_UPLOAD_TYPES = [ext.lstrip(".") for ext in SUPPORTED_EXTENSIONS]

_TEXT_ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")


class _HTMLTextExtractor(HTMLParser):
    """Extract visible text blocks from HTML while ignoring script/style tags."""

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style", "noscript"}:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript"} and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag.lower() in {"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "br"}:
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._chunks.append(data)

    def text(self) -> str:
        return "".join(self._chunks)


def normalize_column_name(name: object) -> str:
    """Convert a source column into a stable snake_case identifier."""
    value = re.sub(r"[^a-zA-Z0-9]+", "_", str(name).strip().lower()).strip("_")
    return value or "unnamed_column"


def normalize_columns(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with unique, stable column names."""
    result = dataframe.copy()
    names: list[str] = []
    counts: dict[str, int] = {}
    for column in result.columns:
        base = normalize_column_name(column)
        counts[base] = counts.get(base, 0) + 1
        names.append(base if counts[base] == 1 else f"{base}_{counts[base]}")
    result.columns = names
    return result


def _read_bytes(source: str | Path | BinaryIO | bytes) -> bytes:
    if isinstance(source, bytes):
        return source
    if isinstance(source, (str, Path)):
        return Path(source).read_bytes()
    if hasattr(source, "seek"):
        source.seek(0)
    data = source.read()
    return data if isinstance(data, bytes) else str(data).encode("utf-8")


def _decode_text(raw: bytes) -> str:
    for encoding in _TEXT_ENCODINGS:
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _sections_to_dataframe(sections: list[tuple[str, str]]) -> pd.DataFrame:
    """Convert extracted document sections into a structured DataFrame for profiling and SQL."""
    rows = []
    for section, content in sections:
        cleaned = re.sub(r"\s+", " ", content).strip()
        if not cleaned:
            continue
        rows.append(
            {
                "document_section": section,
                "content": cleaned,
                "word_count": len(cleaned.split()),
                "char_count": len(cleaned),
            }
        )
    if not rows:
        raise ValueError("No readable text or tabular data could be extracted from the document.")
    return pd.DataFrame(rows)


def _load_delimited(raw: bytes, sep: str | None = None) -> pd.DataFrame:
    last_error: Exception | None = None
    for encoding in _TEXT_ENCODINGS:
        try:
            if sep is not None:
                return pd.read_csv(BytesIO(raw), sep=sep, encoding=encoding)
            dataframe = pd.read_csv(BytesIO(raw), encoding=encoding)
            if len(dataframe.columns) == 1:
                header = str(dataframe.columns[0])
                if ";" in header or "\t" in header:
                    return pd.read_csv(BytesIO(raw), sep=None, engine="python", encoding=encoding)
            return dataframe
        except UnicodeDecodeError as error:
            last_error = error
        except Exception as error:
            last_error = error
            break
    raise ValueError(f"Could not parse delimited file: {last_error}")


def _load_excel(raw: bytes, suffix: str) -> pd.DataFrame:
    engine = "xlrd" if suffix == ".xls" else None
    sheets = pd.read_excel(BytesIO(raw), sheet_name=None, engine=engine)
    non_empty = [(name, df) for name, df in sheets.items() if not df.empty]
    if not non_empty:
        raise ValueError("The uploaded Excel workbook contains no rows.")
    if len(non_empty) == 1:
        return non_empty[0][1]
    frames: list[pd.DataFrame] = []
    for sheet_name, df in non_empty:
        copy = df.copy()
        if "source_sheet" not in copy.columns:
            copy["source_sheet"] = str(sheet_name)
        frames.append(copy)
    return pd.concat(frames, ignore_index=True, sort=False)


def _load_json(raw: bytes, suffix: str) -> pd.DataFrame:
    if suffix in {".jsonl", ".ndjson"}:
        return pd.read_json(BytesIO(raw), lines=True)
    data = json.loads(_decode_text(raw))
    if isinstance(data, list):
        if not data:
            raise ValueError("The uploaded JSON file is empty.")
        if all(isinstance(item, dict) for item in data):
            return pd.json_normalize(data)
        return pd.DataFrame({"value": data})
    if isinstance(data, dict):
        if not data:
            raise ValueError("The uploaded JSON object is empty.")
        if all(isinstance(value, list) for value in data.values()):
            lengths = {len(value) for value in data.values()}
            if len(lengths) == 1:
                return pd.DataFrame(data)
        return pd.json_normalize([data])
    return pd.DataFrame({"value": [data]})


def _load_xml(raw: bytes) -> pd.DataFrame:
    try:
        dataframe = pd.read_xml(BytesIO(raw))
        if not dataframe.empty:
            return dataframe
    except Exception:
        pass
    root = ET.fromstring(_decode_text(raw))
    sections = [
        (elem.tag, elem.text.strip())
        for elem in root.iter()
        if elem.text and elem.text.strip()
    ]
    return _sections_to_dataframe(sections)


def _load_html(raw: bytes) -> pd.DataFrame:
    try:
        tables = pd.read_html(BytesIO(raw))
        non_empty = [table for table in tables if not table.empty]
        if len(non_empty) == 1:
            return non_empty[0]
        if len(non_empty) > 1:
            frames = []
            for index, table in enumerate(non_empty, start=1):
                copy = table.copy()
                copy["source_table"] = f"Table {index}"
                frames.append(copy)
            return pd.concat(frames, ignore_index=True, sort=False)
    except Exception:
        pass
    parser = _HTMLTextExtractor()
    parser.feed(_decode_text(raw))
    blocks = [block.strip() for block in re.split(r"\n+", parser.text()) if block.strip()]
    return _sections_to_dataframe([(f"Block {index}", block) for index, block in enumerate(blocks, start=1)])


def _load_pdf(raw: bytes) -> pd.DataFrame:
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(raw))
    sections: list[tuple[str, str]] = []
    for index, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            sections.append((f"Page {index}", text))
    return _sections_to_dataframe(sections)


def _load_docx(raw: bytes) -> pd.DataFrame:
    from docx import Document

    document = Document(BytesIO(raw))
    sections: list[tuple[str, str]] = []
    for index, paragraph in enumerate(document.paragraphs, start=1):
        if paragraph.text.strip():
            sections.append((f"Paragraph {index}", paragraph.text))
    for t_index, table in enumerate(document.tables, start=1):
        for r_index, row in enumerate(table.rows, start=1):
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                sections.append((f"Table {t_index} Row {r_index}", " | ".join(cells)))
    return _sections_to_dataframe(sections)


def _strip_rtf(text: str) -> str:
    text = re.sub(r"\{\\[^{}]*\}", " ", text)
    text = re.sub(r"\\[a-zA-Z]+-?\d* ?", " ", text)
    return text.replace("{", "").replace("}", "")


def _load_text_document(raw: bytes, suffix: str) -> pd.DataFrame:
    text = _decode_text(raw)
    if suffix == ".rtf":
        text = _strip_rtf(text)
    blocks = [block.strip() for block in re.split(r"\r?\n\s*\r?\n", text) if block.strip()]
    if suffix == ".log" or (len(blocks) == 1 and "\n" in blocks[0]):
        blocks = [line.strip() for line in text.splitlines() if line.strip()]
    return _sections_to_dataframe([(f"Section {index}", block) for index, block in enumerate(blocks, start=1)])


def load_dataframe(source: str | Path | BinaryIO | bytes, filename: str | None = None) -> pd.DataFrame:
    """Load any supported tabular, structured, or text/office document and normalize its columns."""
    name = filename or str(source)
    suffix = Path(name).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(ext.lstrip(".").upper() for ext in SUPPORTED_EXTENSIONS)
        raise ValueError(f"Unsupported file type '{suffix or 'unknown'}'. Supported types: {supported}.")

    raw = _read_bytes(source)
    if suffix == ".csv":
        dataframe = _load_delimited(raw, sep=None)
    elif suffix == ".tsv":
        dataframe = _load_delimited(raw, sep="\t")
    elif suffix in {".xlsx", ".xlsm", ".xls"}:
        dataframe = _load_excel(raw, suffix)
    elif suffix == ".parquet":
        dataframe = pd.read_parquet(BytesIO(raw))
    elif suffix in {".json", ".jsonl", ".ndjson"}:
        dataframe = _load_json(raw, suffix)
    elif suffix == ".xml":
        dataframe = _load_xml(raw)
    elif suffix in {".html", ".htm"}:
        dataframe = _load_html(raw)
    elif suffix == ".pdf":
        dataframe = _load_pdf(raw)
    elif suffix == ".docx":
        dataframe = _load_docx(raw)
    else:
        dataframe = _load_text_document(raw, suffix)

    if dataframe.empty:
        raise ValueError("The uploaded document contains no rows or readable content.")
    normalized = normalize_columns(dataframe)
    canonical, _ = canonicalize_dataframe(normalized)
    return canonical


def load_dataframes(sources: list[tuple[bytes, str]]) -> pd.DataFrame:
    """Load multiple documents of any supported type into one combined dataset with file provenance."""
    if not sources:
        raise ValueError("Upload at least one document.")

    dataframes = [load_dataframe(content, filename) for content, filename in sources]
    if len(dataframes) == 1:
        return dataframes[0]

    source_column = "source_file"
    while any(source_column in dataframe.columns for dataframe in dataframes):
        source_column = f"_{source_column}"
    for dataframe, (_, filename) in zip(dataframes, sources):
        dataframe[source_column] = filename
    return pd.concat(dataframes, ignore_index=True, sort=False)
