from pydantic import BaseModel, Field, field_validator

from app.pipeline.context import ColumnMapping, HeaderDetectionResult, SecondaryHeader
from app.strategies.column_synonyms import CANONICAL_FIELDS


class LLMColumnMappingEntry(BaseModel):
    """OpenAI strict JSON schema requires a list, not a free-form dict."""

    column_index: int = Field(ge=0)
    canonical_field: str

    @field_validator("canonical_field")
    @classmethod
    def validate_canonical_field(cls, value: str) -> str:
        if value not in CANONICAL_FIELDS:
            raise ValueError(f"unknown canonical field: {value}")
        return value


class LLMSecondaryHeaderBlock(BaseModel):
    row_index: int = Field(ge=0)
    columns: list[LLMColumnMappingEntry]


class LLMHeaderDetectionResponse(BaseModel):
    header_row_index: int = Field(ge=0)
    columns: list[LLMColumnMappingEntry]
    confidence: float = Field(ge=0.0, le=1.0)
    secondary_headers: list[LLMSecondaryHeaderBlock] = Field(default_factory=list)

    @field_validator("columns")
    @classmethod
    def columns_not_empty(
        cls, value: list[LLMColumnMappingEntry]
    ) -> list[LLMColumnMappingEntry]:
        if not value:
            raise ValueError("columns must not be empty")
        return value


class LLMHeaderDetectionError(Exception):
    """Raised when LLM output fails validation or the API call fails."""

    def __init__(self, message: str, *, reason: str | None = None) -> None:
        self.reason = reason or message
        super().__init__(message)


def _parse_column_entries(
    entries: list[LLMColumnMappingEntry],
    row_width: int,
) -> dict[int, str]:
    mapping: dict[int, str] = {}
    for entry in entries:
        if entry.column_index < 0 or entry.column_index >= row_width:
            raise LLMHeaderDetectionError(
                f"column index {entry.column_index} out of range for row width {row_width}",
                reason="validation_failed",
            )

        if entry.canonical_field in mapping.values():
            raise LLMHeaderDetectionError(
                f"duplicate mapping for field: {entry.canonical_field}",
                reason="validation_failed",
            )

        mapping[entry.column_index] = entry.canonical_field

    return mapping


def _has_identity_column(mapping: dict[int, str]) -> bool:
    identity = {"vin", "plate", "brand"}
    return bool(identity.intersection(mapping.values()))


def to_header_detection_result(
    response: LLMHeaderDetectionResponse,
    raw_rows: list[list[str | None]],
) -> HeaderDetectionResult:
    if not response.columns:
        raise LLMHeaderDetectionError(
            "LLM returned empty columns list",
            reason="empty_output",
        )

    if response.header_row_index >= len(raw_rows):
        raise LLMHeaderDetectionError(
            f"header_row_index {response.header_row_index} out of range",
            reason="validation_failed",
        )

    header_row = raw_rows[response.header_row_index]
    row_width = len(header_row)

    primary_mapping = _parse_column_entries(response.columns, row_width)
    if not primary_mapping:
        raise LLMHeaderDetectionError(
            "LLM columns list produced no usable columns",
            reason="empty_output",
        )

    if not _has_identity_column(primary_mapping):
        raise LLMHeaderDetectionError(
            "primary header must map at least one of: vin, plate, brand",
            reason="validation_failed",
        )

    secondary: list[SecondaryHeader] = []
    for block in response.secondary_headers:
        if block.row_index >= len(raw_rows):
            raise LLMHeaderDetectionError(
                f"secondary header row_index {block.row_index} out of range",
                reason="validation_failed",
            )
        if block.row_index == response.header_row_index:
            raise LLMHeaderDetectionError(
                "secondary header cannot repeat the primary header row",
                reason="validation_failed",
            )

        secondary_width = len(raw_rows[block.row_index])
        secondary_mapping = _parse_column_entries(block.columns, secondary_width)
        if not _has_identity_column(secondary_mapping):
            raise LLMHeaderDetectionError(
                "secondary header must map at least one of: vin, plate, brand",
                reason="validation_failed",
            )

        secondary.append(
            SecondaryHeader(
                row_index=block.row_index,
                column_mapping=ColumnMapping(mapping=secondary_mapping),
            )
        )

    return HeaderDetectionResult(
        row_index=response.header_row_index,
        method="llm",
        confidence=response.confidence,
        column_mapping=ColumnMapping(mapping=primary_mapping),
        secondary_headers=secondary,
    )
