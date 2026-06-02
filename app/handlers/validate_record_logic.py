from app.pipeline.context import NormalizedRecord
from app.schemas.extract_response import CanonicalVehicleData, ExtractRecord, RecordStatus

CANONICAL_FIELD_COUNT = 7


def _has_identity(fields: dict) -> bool:
    return bool(fields.get("vin") or fields.get("plate") or fields.get("brand"))


def _collect_missing_optional_warnings(fields: dict, existing: list[str]) -> list[str]:
    warnings = list(existing)
    if not fields.get("vin") and "missing_vin" not in warnings:
        warnings.append("missing_vin")
    if not fields.get("plate") and "missing_plate" not in warnings:
        warnings.append("missing_plate")
    return warnings


def compute_record_status(record: NormalizedRecord) -> tuple[RecordStatus, list[str], CanonicalVehicleData | None]:
    fields = record.fields
    warnings = list(record.normalization_warnings)

    if not _has_identity(fields):
        return "rejected", warnings, None

    brand = fields.get("brand")
    model = fields.get("model")
    year = fields.get("year")

    if not brand or not model or year is None:
        return "rejected", warnings, None

    try:
        data = CanonicalVehicleData(
            vin=fields.get("vin"),
            plate=fields.get("plate"),
            brand=brand,
            model=model,
            year=year,
            value_mxn=fields.get("value_mxn"),
            use=fields.get("use"),
        )
    except ValueError:
        return "rejected", warnings, None

    warnings = _collect_missing_optional_warnings(fields, warnings)

    if warnings:
        return "warning", warnings, data

    return "valid", warnings, data


def compute_record_confidence(
    header_confidence: float,
    data: CanonicalVehicleData | None,
    status: RecordStatus,
    warnings: list[str],
) -> float:
    if status == "rejected" or data is None:
        return 0.0

    populated = sum(
        1
        for value in (
            data.vin,
            data.plate,
            data.brand,
            data.model,
            data.year,
            data.value_mxn,
            data.use,
        )
        if value is not None
    )
    field_completeness = populated / CANONICAL_FIELD_COUNT
    normalization_penalty = 0.85 if status == "warning" else 1.0

    confidence = header_confidence * field_completeness * normalization_penalty
    return max(0.0, min(1.0, round(confidence, 4)))


def validate_records(
    records: list[NormalizedRecord],
    header_confidence: float,
) -> list[ExtractRecord]:
    extract_records: list[ExtractRecord] = []

    for record in records:
        status, warnings, data = compute_record_status(record)
        confidence = compute_record_confidence(header_confidence, data, status, warnings)
        extract_records.append(
            ExtractRecord(
                row_index=record.row_index,
                data=data,
                status=status,
                warnings=warnings,
                confidence=confidence,
            )
        )

    return extract_records
