import pytest

from app.handlers.map_columns_logic import map_rows, should_skip_row
from app.pipeline.context import ColumnMapping, HeaderDetectionResult, SecondaryHeader
from tests.handlers.test_header_fallback import HARD_CSV_RAW_ROWS


def _easy_header() -> HeaderDetectionResult:
    return HeaderDetectionResult(
        row_index=0,
        method="fallback",
        confidence=0.69,
        column_mapping=ColumnMapping(
            mapping={
                0: "vin",
                1: "plate",
                2: "brand",
                3: "model",
                4: "year",
                5: "value_mxn",
                6: "use",
            }
        ),
    )


def _hard_header() -> HeaderDetectionResult:
    column_mapping = {
        0: "vin",
        1: "plate",
        2: "brand",
        3: "model",
        4: "year",
        5: "value_mxn",
        6: "use",
    }
    return HeaderDetectionResult(
        row_index=2,
        method="fallback",
        confidence=0.69,
        column_mapping=ColumnMapping(mapping=dict(column_mapping)),
        secondary_headers=[
            SecondaryHeader(
                row_index=14,
                column_mapping=ColumnMapping(mapping=dict(column_mapping)),
            )
        ],
    )


def test_map_columns_easy_csv():
    raw_rows = [
        ["VIN", "Plate", "Brand", "Model", "Year", "Insured Value (MXN)", "Use"],
        ["1HGBH41JXMN109186", "ABC-123-A", "Toyota", "Hilux", "2020", "420000", "Particular"],
    ]

    mapped = map_rows(raw_rows, _easy_header())

    assert len(mapped) == 1
    assert mapped[0].row_index == 1
    assert mapped[0].fields["vin"] == "1HGBH41JXMN109186"
    assert mapped[0].fields["brand"] == "Toyota"
    assert mapped[0].fields["year"] == "2020"


def test_map_columns_skips_primary_header_row():
    raw_rows = [
        ["VIN", "Plate", "Brand", "Model", "Year", "Insured Value (MXN)", "Use"],
        ["1HGBH41JXMN109186", "ABC-123-A", "Toyota", "Hilux", "2020", "420000", "Particular"],
    ]

    assert should_skip_row(0, raw_rows[0], _easy_header()) is True


def test_map_columns_hard_csv_includes_both_sections():
    mapped = map_rows(HARD_CSV_RAW_ROWS, _hard_header())

    row_indices = {row.row_index for row in mapped}
    assert 3 in row_indices
    assert 15 in row_indices
    assert 2 not in row_indices
    assert 13 not in row_indices
    assert 14 not in row_indices


def test_map_columns_hard_csv_junk_row_still_mapped():
    mapped = map_rows(HARD_CSV_RAW_ROWS, _hard_header())
    junk_row = next(row for row in mapped if row.row_index == 10)

    assert junk_row.fields["brand"] == "Trailer hitch — accesorio"
    assert junk_row.fields["value_mxn"] == "450"


def test_map_columns_hard_csv_usd_value_preserved_as_raw():
    mapped = map_rows(HARD_CSV_RAW_ROWS, _hard_header())
    usd_row = next(row for row in mapped if row.row_index == 18)

    assert usd_row.fields["value_mxn"] == "$28,000 USD"
