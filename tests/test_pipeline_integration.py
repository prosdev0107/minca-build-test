from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.handlers.build_response import BuildResponseHandler
from app.handlers.detect_header import DetectHeaderHandler
from app.handlers.extract_source import ExtractSourceHandler
from app.handlers.map_columns import MapColumnsHandler
from app.handlers.normalize_record import NormalizeRecordHandler
from app.handlers.validate_record import ValidateRecordHandler
from app.main import app
from app.pipeline.base import ExtractPipeline
from app.pipeline.context import ColumnMapping, HeaderDetectionResult, PipelineContext
from app.strategies.header_fallback import HeaderFallbackStrategy
from tests.handlers.test_detect_header import GarbageLLMStrategy, StubLLMStrategy

SAMPLE_DATA = Path(__file__).resolve().parents[1] / "sample_data"


def _pipeline_with_stub_header() -> ExtractPipeline:
    llm_result = HeaderDetectionResult(
        row_index=0,
        method="llm",
        confidence=0.95,
        column_mapping=ColumnMapping(
            mapping={0: "vin", 1: "plate", 2: "brand", 3: "model", 4: "year", 5: "value_mxn", 6: "use"}
        ),
    )
    return ExtractPipeline(
        handlers=[
            ExtractSourceHandler(),
            DetectHeaderHandler(
                llm_strategy=StubLLMStrategy(result=llm_result),
                fallback_strategy=HeaderFallbackStrategy(),
            ),
            MapColumnsHandler(),
            NormalizeRecordHandler(),
            ValidateRecordHandler(),
            BuildResponseHandler(),
        ]
    )


@pytest.mark.asyncio
async def test_health():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_extract_empty_file_returns_422():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/extract",
            files={"file": ("empty.csv", b"", "text/csv")},
        )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_extract_unsupported_format_returns_422():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/extract",
            files={"file": ("fleet.txt", b"hello", "text/plain")},
        )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_pipeline_runs_easy_csv_with_stubbed_header_detection():
    pipeline = _pipeline_with_stub_header()
    content = (
        "VIN,Plate,Brand,Model,Year,Insured Value (MXN),Use\n"
        "1HGBH41JXMN109186,ABC-123-A,Toyota,Hilux,2020,420000,Particular\n"
    ).encode()

    ctx = PipelineContext(filename="easy.csv", content=content)
    result = await pipeline.run(ctx)

    assert result.response is not None
    assert result.response.header_detection.method == "llm"
    assert result.response.header_detection.row_index == 0
    assert len(result.mapped_rows) == 1
    assert result.mapped_rows[0].fields["vin"] == "1HGBH41JXMN109186"
    assert result.response.summary.total_rows == 1
    assert result.response.summary.valid == 1
    assert result.response.summary.rejected == 0
    assert result.response.records[0].data.brand == "TOYOTA"


def _pipeline_with_llm_fallback() -> ExtractPipeline:
    return ExtractPipeline(
        handlers=[
            ExtractSourceHandler(),
            DetectHeaderHandler(
                llm_strategy=GarbageLLMStrategy(),
                fallback_strategy=HeaderFallbackStrategy(),
            ),
            MapColumnsHandler(),
            NormalizeRecordHandler(),
            ValidateRecordHandler(),
            BuildResponseHandler(),
        ]
    )


@pytest.mark.asyncio
async def test_pipeline_runs_hard_csv_with_fallback():
    content = (SAMPLE_DATA / "hard.csv").read_bytes()
    ctx = PipelineContext(filename="hard.csv", content=content)
    result = await _pipeline_with_llm_fallback().run(ctx)

    assert result.response is not None
    assert result.response.header_detection.method == "fallback"
    assert result.response.header_detection.row_index == 2
    assert result.response.summary.total_rows >= 17
    assert result.response.summary.rejected >= 1
    assert any("usd_converted_to_mxn" in record.warnings for record in result.response.records)


@pytest.mark.asyncio
async def test_pipeline_runs_medium_xlsx_with_fallback():
    medium_path = SAMPLE_DATA / "medium.xlsx"
    content = medium_path.read_bytes()
    ctx = PipelineContext(filename="medium.xlsx", content=content)
    result = await _pipeline_with_llm_fallback().run(ctx)

    assert result.response is not None
    assert result.response.header_detection.method == "fallback"
    assert result.response.header_detection.row_index == 4
    assert result.response.summary.total_rows == 15
    assert result.response.summary.rejected >= 1

    subtotal = next(record for record in result.response.records if record.row_index == 19)
    assert subtotal.status == "rejected"
    assert subtotal.data is None

    missing_vin_rows = [
        record for record in result.response.records if "missing_vin" in record.warnings
    ]
    assert len(missing_vin_rows) >= 2


@pytest.mark.asyncio
async def test_extract_whitespace_only_file_returns_422():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/extract",
            files={"file": ("blank.csv", b"   \n  \n", "text/csv")},
        )
    assert response.status_code == 422
