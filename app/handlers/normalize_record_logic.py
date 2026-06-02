from app.normalizers.fields import (
    normalize_brand,
    normalize_model,
    normalize_plate,
    normalize_use,
    normalize_value_mxn,
    normalize_vin,
    normalize_year,
)
from app.pipeline.context import MappedRow, NormalizedRecord


def normalize_mapped_row(row: MappedRow) -> NormalizedRecord:
    warnings: list[str] = []

    vin, vin_warnings = normalize_vin(row.fields.get("vin"))
    warnings.extend(vin_warnings)

    plate, plate_warnings = normalize_plate(row.fields.get("plate"))
    warnings.extend(plate_warnings)

    brand = normalize_brand(row.fields.get("brand"))
    model = normalize_model(row.fields.get("model"))

    year, year_warnings = normalize_year(row.fields.get("year"))
    warnings.extend(year_warnings)

    value_mxn, value_warnings = normalize_value_mxn(row.fields.get("value_mxn"))
    warnings.extend(value_warnings)

    use = normalize_use(row.fields.get("use"))

    return NormalizedRecord(
        row_index=row.row_index,
        fields={
            "vin": vin,
            "plate": plate,
            "brand": brand,
            "model": model,
            "year": year,
            "value_mxn": value_mxn,
            "use": use,
        },
        normalization_warnings=warnings,
    )


def normalize_mapped_rows(rows: list[MappedRow]) -> list[NormalizedRecord]:
    return [normalize_mapped_row(row) for row in rows]
