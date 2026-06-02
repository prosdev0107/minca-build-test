import pytest

from app.handlers.normalize_record_logic import normalize_mapped_row
from app.handlers.validate_record_logic import compute_record_status, validate_records
from app.normalizers.fields import (
    normalize_plate,
    normalize_value_mxn,
    normalize_year,
)
from app.pipeline.context import MappedRow, NormalizedRecord


def test_normalize_year_short_form():
    year, warnings = normalize_year("'20")
    assert year == 2020
    assert "year_inferred" in warnings


def test_normalize_year_date_string():
    year, warnings = normalize_year("2020-01-01")
    assert year == 2020
    assert "year_inferred" in warnings


def test_normalize_year_float_string():
    year, warnings = normalize_year("2020.0")
    assert year == 2020
    assert "year_inferred" in warnings


def test_normalize_value_usd_conversion():
    value, warnings = normalize_value_mxn("$28,000 USD")
    assert value == pytest.approx(490000.0)
    assert "usd_converted_to_mxn" in warnings


def test_normalize_plate_removes_dashes():
    plate, _ = normalize_plate("ABC-123-A")
    assert plate == "ABC123A"


def test_normalize_mapped_row_easy_record():
    mapped = MappedRow(
        row_index=1,
        fields={
            "vin": "1HGBH41JXMN109186",
            "plate": "ABC-123-A",
            "brand": "Toyota",
            "model": "Hilux",
            "year": "2020",
            "value_mxn": "420000",
            "use": "Particular",
        },
    )

    normalized = normalize_mapped_row(mapped)

    assert normalized.fields["brand"] == "TOYOTA"
    assert normalized.fields["plate"] == "ABC123A"
    assert normalized.fields["year"] == 2020
    assert normalized.fields["use"] == "PARTICULAR"
    assert normalized.normalization_warnings == []


def test_validate_record_rejects_missing_identity():
    record = NormalizedRecord(
        row_index=10,
        fields={
            "vin": None,
            "plate": None,
            "brand": None,
            "model": "Trailer hitch",
            "year": None,
            "value_mxn": 450.0,
            "use": None,
        },
    )

    status, _, data = compute_record_status(record)
    assert status == "rejected"
    assert data is None


def test_validate_record_warning_for_missing_vin():
    record = NormalizedRecord(
        row_index=1,
        fields={
            "vin": None,
            "plate": "ABC123A",
            "brand": "TOYOTA",
            "model": "Hilux",
            "year": 2020,
            "value_mxn": 420000.0,
            "use": "PARTICULAR",
        },
    )

    status, warnings, data = compute_record_status(record)
    assert status == "warning"
    assert "missing_vin" in warnings
    assert data is not None


def test_validate_records_assigns_confidence():
    records = [
        NormalizedRecord(
            row_index=1,
            fields={
                "vin": "1HGBH41JXMN109186",
                "plate": "ABC123A",
                "brand": "TOYOTA",
                "model": "Hilux",
                "year": 2020,
                "value_mxn": 420000.0,
                "use": "PARTICULAR",
            },
        )
    ]

    extract_records = validate_records(records, header_confidence=0.9)
    assert extract_records[0].status == "valid"
    assert extract_records[0].confidence == pytest.approx(0.9)
