from dataclasses import dataclass, field
from typing import Any, Optional

from app.schemas.extract_response import ExtractRecord, ExtractResponse, HeaderDetection


@dataclass
class ColumnMapping:
    """Maps spreadsheet column index to a canonical field name."""

    mapping: dict[int, str]


@dataclass
class SecondaryHeader:
    row_index: int
    column_mapping: ColumnMapping


@dataclass
class HeaderDetectionResult:
    row_index: int
    method: str  # "llm" | "fallback"
    confidence: float
    column_mapping: ColumnMapping
    secondary_headers: list[SecondaryHeader] = field(default_factory=list)


@dataclass
class MappedRow:
    row_index: int
    fields: dict[str, Optional[str]]


@dataclass
class NormalizedRecord:
    row_index: int
    fields: dict[str, Any]
    normalization_warnings: list[str] = field(default_factory=list)


@dataclass
class PipelineContext:
    filename: str
    content: bytes
    content_type: Optional[str] = None

    raw_rows: list[list[Optional[str]]] = field(default_factory=list)
    encoding: Optional[str] = None

    header_detection: Optional[HeaderDetectionResult] = None
    mapped_rows: list[MappedRow] = field(default_factory=list)
    normalized_records: list[NormalizedRecord] = field(default_factory=list)
    records: list[ExtractRecord] = field(default_factory=list)
    response: Optional[ExtractResponse] = None

    def to_header_detection_schema(self) -> HeaderDetection:
        if self.header_detection is None:
            raise ValueError("header_detection has not been set")
        return HeaderDetection(
            row_index=self.header_detection.row_index,
            method=self.header_detection.method,  # type: ignore[arg-type]
            confidence=self.header_detection.confidence,
        )
