from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


RecordStatus = Literal["valid", "warning", "rejected"]
HeaderMethod = Literal["llm", "fallback"]


class CanonicalVehicleData(BaseModel):
    vin: Optional[str] = None
    plate: Optional[str] = None
    brand: str
    model: str
    year: int
    value_mxn: Optional[float] = None
    use: Optional[str] = None

    @field_validator("year")
    @classmethod
    def validate_year(cls, value: int) -> int:
        if value < 1980 or value > 2027:
            raise ValueError(f"year out of range: {value}")
        return value


class HeaderDetection(BaseModel):
    row_index: int
    method: HeaderMethod
    confidence: float = Field(ge=0.0, le=1.0)


class ExtractRecord(BaseModel):
    row_index: int
    data: Optional[CanonicalVehicleData] = None
    status: RecordStatus
    warnings: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)


class Summary(BaseModel):
    total_rows: int
    valid: int
    warning: int
    rejected: int


class ExtractResponse(BaseModel):
    header_detection: HeaderDetection
    records: list[ExtractRecord]
    summary: Summary
