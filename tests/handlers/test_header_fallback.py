from pathlib import Path

import pytest

from app.handlers.extract_source import ExtractSourceHandler
from app.pipeline.base import PipelineError
from app.pipeline.context import PipelineContext
from app.strategies.header_fallback import HeaderFallbackStrategy
from app.strategies.header_fallback_scoring import (
    find_header_candidates,
    is_data_row,
    match_cell_to_field,
    normalize_cell,
    score_row,
)

SAMPLE_DATA = Path(__file__).resolve().parents[2] / "sample_data"


HARD_CSV_RAW_ROWS: list[list[str | None]] = [
    ["Aseguradora Latinoamericana — Cotización Q1 2026"],
    [None],
    ["NIV", "Placa", "Marca", "Modelo", "Año", "Valor Asegurado MXN", "Uso"],
    ["1G1ZT53826F100001", "AAC-001-A", "Chevrolet", "Aveo", "2020", "180000", "Particular"],
    ["3N1AB7AP0HY100002", "AAC-002-B", "Nissan", "Sentra", "2019", "215000", "Particular"],
    ["JTDBT4K3XB1100003", "AAC-003-C", "Toyota", "Yaris", "2021", "245000", "Particular"],
    ["3VWRA81H6AM100004", "AAC-004-D", "Volkswagen", "Bora", "'20", "260000", "Particular"],
    ["1FAHP3F22CL100005", "AAC-005-E", "Ford", "Focus", "2018", "210000", "Particular"],
    ["JM1BL1L84C1100006", "AAC-006-F", "Mazda", "3", "2020-01-01", "275000", "Particular"],
    ["KMHCT4AE0CU100007", "AAC-007-G", "Hyundai", "Accent", "2022", "265000", "Particular"],
    [None, None, "Trailer hitch — accesorio", None, None, "450", None],
    ["1N4AL2AP9BN100008", "AAC-008-H", "Nissan", "Altima", "2017", "245000", "Carga"],
    ["3CZRE3H56AG100009", "AAC-009-I", "Honda", "CR-V", "2021", "445000", "Particular"],
    ["--- Página 2 / Page 2 ---"],
    ["VIN", "Plate", "Make", "Model", "Year", "Insured Value", "Vehicle Use"],
    ["1FMCU0F70EUA10010", "AAC-010-J", "Ford", "Escape", "2022", "510000", "Particular"],
    ["2HGFB2F50EH100011", "AAC-011-K", "Honda", "Civic", "2020.0", "295000", "Particular"],
    ["JN8AS5MV4CW100012", "AAC-012-L", "Nissan", "Rogue", "2019", "385000", "Particular"],
    ["1FTFW1EF5BFA10013", "AAC-013-M", "Ford", "F-150", "2021", "$28,000 USD", "Carga"],
    ["3FA6P0H72ER100014", "AAC-014-N", "Ford", "Fusion", "2018", "275000", "Particular"],
    ["WAUBFAFL3BN100015", "AAC-015-O", "Audi", "A4", "2022", "615000", "Particular"],
    ["1HGCV1F30JA100016", "AAC-016-P", "Honda", "Accord", "2020", "385000", "Particular"],
    ["JTHBE262X65010017", "AAC-017-Q", "Lexus", "ES350", "2021", "720000", "Particular"],
]


async def _load_sample_rows(filename: str) -> list[list[str | None]]:
    content = (SAMPLE_DATA / filename).read_bytes()
    ctx = PipelineContext(filename=filename, content=content)
    ctx = await ExtractSourceHandler().handle(ctx)
    return ctx.raw_rows


@pytest.mark.asyncio
async def test_fallback_easy_csv():
    raw_rows = await _load_sample_rows("easy.csv")
    strategy = HeaderFallbackStrategy()
    ctx = PipelineContext(filename="easy.csv", content=b"", raw_rows=raw_rows)

    result = await strategy.detect(ctx)

    assert result.method == "fallback"
    assert result.row_index == 0
    assert result.column_mapping.mapping == {
        0: "vin",
        1: "plate",
        2: "brand",
        3: "model",
        4: "year",
        5: "value_mxn",
        6: "use",
    }
    assert result.secondary_headers == []
    assert result.confidence == pytest.approx(0.69)


@pytest.mark.asyncio
async def test_fallback_hard_csv_primary():
    raw_rows = await _load_sample_rows("hard.csv")
    strategy = HeaderFallbackStrategy()
    ctx = PipelineContext(filename="hard.csv", content=b"", raw_rows=raw_rows)

    result = await strategy.detect(ctx)

    assert result.method == "fallback"
    assert result.row_index == 2
    assert result.column_mapping.mapping[0] == "vin"
    assert result.column_mapping.mapping[2] == "brand"
    assert result.column_mapping.mapping[4] == "year"


@pytest.mark.asyncio
async def test_fallback_hard_csv_secondary():
    raw_rows = await _load_sample_rows("hard.csv")
    strategy = HeaderFallbackStrategy()
    ctx = PipelineContext(filename="hard.csv", content=b"", raw_rows=raw_rows)

    result = await strategy.detect(ctx)

    assert len(result.secondary_headers) == 1
    secondary = result.secondary_headers[0]
    assert secondary.row_index == 14
    assert secondary.column_mapping.mapping[0] == "vin"
    assert secondary.column_mapping.mapping[2] == "brand"
    assert secondary.column_mapping.mapping[6] == "use"


@pytest.mark.asyncio
async def test_fallback_skips_metadata_and_data():
    raw_rows = await _load_sample_rows("hard.csv")
    candidates = find_header_candidates(raw_rows)
    candidate_indices = {candidate.row_index for candidate in candidates}

    assert 0 not in candidate_indices
    assert 3 not in candidate_indices
    assert 13 not in candidate_indices


@pytest.mark.asyncio
async def test_fallback_no_header_raises_422():
    raw_rows = [
        ["Broker quote request Q1 2026"],
        ["Some notes about the fleet"],
    ]
    strategy = HeaderFallbackStrategy()
    ctx = PipelineContext(filename="junk.csv", content=b"", raw_rows=raw_rows)

    with pytest.raises(PipelineError) as exc_info:
        await strategy.detect(ctx)

    assert exc_info.value.status_code == 422
    assert "Could not detect header row" in exc_info.value.detail


def test_normalize_cell_strips_accents():
    assert normalize_cell("Año") == "ano"


def test_match_cell_to_field_insured_value_mxn():
    assert match_cell_to_field("Insured Value (MXN)") == "value_mxn"
    assert match_cell_to_field("Valor Asegurado MXN") == "value_mxn"


def test_score_row_spanish_headers():
    row = ["NIV", "Placa", "Marca", "Modelo", "Año", "Valor Asegurado MXN", "Uso"]
    score, mapping = score_row(row)
    assert score == 7
    assert mapping[0] == "vin"
    assert mapping[4] == "year"


def test_match_cell_to_field_bilingual_slash_headers():
    assert match_cell_to_field("NIV / VIN") == "vin"
    assert match_cell_to_field("Placa / Plate") == "plate"
    assert match_cell_to_field("Marca / Brand") == "brand"
    assert match_cell_to_field("Modelo / Model") == "model"
    assert match_cell_to_field("Año / Year") == "year"
    assert match_cell_to_field("Uso / Use") == "use"


def test_score_row_bilingual_slash_headers():
    row = [
        "NIV / VIN",
        "Placa / Plate",
        "Marca / Brand",
        "Modelo / Model",
        "Año / Year",
        "Suma Asegurada (MXN)",
        "Uso / Use",
    ]
    score, mapping = score_row(row)
    assert score == 7
    assert mapping[0] == "vin"
    assert mapping[5] == "value_mxn"


@pytest.mark.asyncio
async def test_fallback_medium_xlsx_header():
    raw_rows = await _load_sample_rows("medium.xlsx")
    strategy = HeaderFallbackStrategy()
    ctx = PipelineContext(filename="medium.xlsx", content=b"", raw_rows=raw_rows)

    result = await strategy.detect(ctx)

    assert result.method == "fallback"
    assert result.row_index == 4
    assert result.column_mapping.mapping[0] == "vin"
    assert result.column_mapping.mapping[5] == "value_mxn"
