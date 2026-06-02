import csv
import io
from pathlib import Path

import chardet
import pandas as pd

from app.logging.pipeline_logger import PipelineLogger
from app.pipeline.base import PipelineError
from app.pipeline.context import PipelineContext
from app.strategies.header_fallback_scoring import is_empty_row

log = PipelineLogger("ExtractSourceHandler")

SUPPORTED_EXTENSIONS = {".csv", ".xlsx"}


class ExtractSourceHandler:
    async def handle(self, ctx: PipelineContext) -> PipelineContext:
        if not ctx.content:
            log.fail("uploaded file is empty")
            raise PipelineError(422, "Uploaded file is empty")

        suffix = Path(ctx.filename or "").suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            log.fail("unsupported file format: %s", suffix or "unknown")
            raise PipelineError(
                422,
                f"Unsupported file format '{suffix or 'unknown'}'. Use CSV or XLSX.",
            )

        try:
            if suffix == ".csv":
                ctx.raw_rows, ctx.encoding = _read_csv(ctx.content)
            else:
                ctx.raw_rows, ctx.encoding = _read_xlsx(ctx.content)
        except PipelineError:
            raise
        except Exception as exc:
            log.fail("parse error: %s", exc)
            raise PipelineError(422, f"Failed to parse uploaded file: {exc}") from exc

        if not ctx.raw_rows or all(is_empty_row(row) for row in ctx.raw_rows):
            log.fail("file contains no parseable rows")
            raise PipelineError(422, "File contains no parseable rows")

        log.success(
            "parsed %d rows from %s (encoding=%s)",
            len(ctx.raw_rows),
            suffix,
            ctx.encoding or "n/a",
        )
        return ctx


def _decode_content(content: bytes) -> tuple[str, str]:
    detected = chardet.detect(content)
    encoding = detected.get("encoding") or "utf-8"

    for candidate in (encoding, "utf-8", "latin-1"):
        try:
            return content.decode(candidate), candidate
        except UnicodeDecodeError:
            continue

    return content.decode("latin-1", errors="replace"), "latin-1"


def _normalize_csv_row(row: list[str]) -> list[str | None]:
    if not row:
        return []

    values: list[str | None] = []
    for cell in row:
        stripped = cell.strip()
        values.append(stripped if stripped else None)

    return values


def _read_csv(content: bytes) -> tuple[list[list[str | None]], str]:
    text, encoding = _decode_content(content)
    rows: list[list[str | None]] = []

    try:
        reader = csv.reader(io.StringIO(text))
        for row in reader:
            rows.append(_normalize_csv_row(row))
    except csv.Error as exc:
        raise PipelineError(422, f"Failed to parse CSV file: {exc}") from exc

    return rows, encoding


def _read_xlsx(content: bytes) -> tuple[list[list[str | None]], None]:
    try:
        frame = pd.read_excel(
            io.BytesIO(content),
            header=None,
            dtype=str,
            keep_default_na=False,
        )
    except Exception as exc:
        raise PipelineError(422, f"Failed to parse XLSX file: {exc}") from exc

    return _frame_to_rows(frame), None


def _frame_to_rows(frame: pd.DataFrame) -> list[list[str | None]]:
    rows: list[list[str | None]] = []
    for _, row in frame.iterrows():
        values: list[str | None] = []
        for value in row.tolist():
            if value is None or (isinstance(value, float) and pd.isna(value)):
                values.append(None)
            else:
                text = str(value).strip()
                values.append(text or None)
        rows.append(values)
    return rows
