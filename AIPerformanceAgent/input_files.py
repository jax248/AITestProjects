"""
Direct, deterministic loaders for the fixed-name artifacts in input/.

Same architectural principle as the ADO Test Agent baseline's
ado_mcp/raw_tools.py: fetching is a plain Python function, never something
an LLM decides to do. Every loader here does existence-check + parse and
returns plain text (or, for the architecture diagram, raw image/PDF bytes)
ready to hand straight to an agent - no agent ever reaches back into this
module itself.

NeoLoad CSV exports carry a metadata block above the real header row
(lines starting with "#", including at least one *quoted* comment line
like `"# Connectors: ..."` that plain pandas comment='#' does NOT catch,
because pandas only recognizes a comment marker at the start of the raw
line, not after quote-stripping). _clean_csv_text() strips both forms
before handing the text to pandas - confirmed against real exports; if a
future export's metadata block looks different, verify against a real file
again rather than assuming this still holds.
"""

import io
from pathlib import Path
from typing import List, Optional, Tuple

import pandas as pd
from docx import Document
from docx.table import Table as DocxTable
from docx.text.paragraph import Paragraph

from config import settings

INPUT_DIR = Path(__file__).parent / settings.app.input_dir

# Extensions tried, in order, for each artifact "kind".
TEXT_EXTS = [".md", ".txt", ".docx"]
TABLE_EXTS = [".csv", ".xlsx", ".xls"]
IMAGE_EXTS = [".png", ".jpg", ".jpeg", ".webp"]

MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
}


def _resolve(stem: str, exts: List[str]) -> Optional[Path]:
    for ext in exts:
        candidate = INPUT_DIR / f"{stem}{ext}"
        if candidate.exists():
            return candidate
    return None


def _clean_csv_text(raw: str) -> str:
    kept = []
    for line in raw.splitlines():
        stripped = line.strip()
        unquoted = stripped[1:-1] if stripped.startswith('"') and stripped.endswith('"') else stripped
        if not unquoted or unquoted.startswith("#"):
            continue
        kept.append(line)
    return "\n".join(kept)


def _read_table(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".csv":
        cleaned = _clean_csv_text(path.read_text())
        return pd.read_csv(io.StringIO(cleaned))
    return pd.read_excel(path)


def _load_table_as_text(path: Path) -> str:
    return _read_table(path).to_markdown(index=False)


def _iter_docx_blocks(doc: Document):
    for child in doc.element.body.iterchildren():
        if child.tag.endswith("}p"):
            yield Paragraph(child, doc)
        elif child.tag.endswith("}tbl"):
            yield DocxTable(child, doc)


def _load_docx_as_text(path: Path) -> str:
    """Paragraphs and tables in document order; tables rendered as
    pipe-delimited rows so NFR/SLA threshold tables stay readable."""
    doc = Document(str(path))
    lines: List[str] = []
    for block in _iter_docx_blocks(doc):
        if isinstance(block, Paragraph):
            text = block.text.strip()
            if text:
                lines.append(text)
        else:
            for row in block.rows:
                lines.append(" | ".join(cell.text.strip() for cell in row.cells))
            lines.append("")
    return "\n".join(lines)


def _load_text_or_table(stem: str) -> Optional[str]:
    path = _resolve(stem, TABLE_EXTS)
    if path:
        return _load_table_as_text(path)

    path = _resolve(stem, [".docx"])
    if path:
        return _load_docx_as_text(path)

    path = _resolve(stem, [".md", ".txt"])
    if path:
        return path.read_text()

    return None


def check_missing(required_stems: List[str]) -> List[str]:
    """Returns the subset of required_stems that have no file present under
    any known extension. Call this before launching any flow."""
    missing = []
    for stem in required_stems:
        all_exts = TABLE_EXTS + TEXT_EXTS + IMAGE_EXTS
        if _resolve(stem, all_exts) is None:
            missing.append(stem)
    return missing


def load_nfr_sla() -> Optional[str]:
    return _load_text_or_table(settings.app.files.nfr_sla)


def load_baseline_results() -> Optional[str]:
    return _load_text_or_table(settings.app.files.baseline_results)


def load_peak_results() -> Optional[str]:
    return _load_text_or_table(settings.app.files.peak_results)


def _get_run_timestamp_window(stem: str) -> Optional[Tuple[str, str]]:
    """Min/max Timestamp from a results CSV, used to scope the (much larger,
    often multi-run) infra monitor export down to the window that actually
    overlaps the run in question."""
    path = _resolve(stem, TABLE_EXTS)
    if not path:
        return None
    df = _read_table(path)
    ts = pd.to_datetime(df["Timestamp"])
    return str(ts.min()), str(ts.max())


def load_infra_monitors(scope: str = "peak") -> Optional[str]:
    """scope='peak' (default) filters infra data to the peak run's own
    timestamp window - Agent 3 correlates anomalies against infra state
    during THAT run, not the baseline run also present in the same export.
    scope='all' returns everything unfiltered."""
    path = _resolve(settings.app.files.infra_monitors, TABLE_EXTS)
    if not path:
        return _load_text_or_table(settings.app.files.infra_monitors)  # falls through to text formats

    df = _read_table(path)

    if scope == "peak":
        window = _get_run_timestamp_window(settings.app.files.peak_results)
        if window:
            start, end = pd.to_datetime(window[0]), pd.to_datetime(window[1])
            ts = pd.to_datetime(df["Timestamp"])
            df = df[(ts >= start) & (ts <= end)]

    return df.to_markdown(index=False)


def load_architecture_diagram() -> Optional[Tuple[bytes, str]]:
    """Returns (raw_bytes, media_type) for direct multimodal use - no OCR/
    text extraction. Tries image formats first, then PDF."""
    path = _resolve(settings.app.files.architecture_diagram, IMAGE_EXTS + [".pdf"])
    if not path:
        return None
    media_type = MEDIA_TYPES[path.suffix.lower()]
    return path.read_bytes(), media_type
