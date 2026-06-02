from pathlib import Path

import pytest

from app.handlers.detect_header import DetectHeaderHandler
from app.handlers.extract_source import ExtractSourceHandler
from app.handlers.map_columns import MapColumnsHandler
from app.handlers.normalize_record import NormalizeRecordHandler
from app.handlers.validate_record import ValidateRecordHandler
from app.pipeline.context import PipelineContext
from app.strategies.header_fallback import HeaderFallbackStrategy
from tests.handlers.test_detect_header import StubLLMStrategy


@pytest.mark.asyncio
async def test_full_pipeline_easy_csv_with_fallback():
    content = (Path(__file__).resolve().parents[2] / "sample_data" / "easy.csv").read_bytes()
    ctx = PipelineContext(filename="easy.csv", content=content)
    ctx = await ExtractSourceHandler().handle(ctx)
    ctx = await DetectHeaderHandler(
        llm_strategy=StubLLMStrategy(error=RuntimeError("api down")),
        fallback_strategy=HeaderFallbackStrategy(),
    ).handle(ctx)
    ctx = await MapColumnsHandler().handle(ctx)
    ctx = await NormalizeRecordHandler().handle(ctx)
    ctx = await ValidateRecordHandler().handle(ctx)

    assert len(ctx.mapped_rows) == 10
    assert len(ctx.records) == 10
    assert all(record.status == "valid" for record in ctx.records)
    assert ctx.records[0].data is not None
    assert ctx.records[0].data.brand == "TOYOTA"
    assert ctx.records[0].data.plate == "ABC123A"


@pytest.mark.asyncio
async def test_full_pipeline_hard_csv_junk_row_rejected():
    from tests.handlers.test_header_fallback import HARD_CSV_RAW_ROWS

    ctx = PipelineContext(filename="hard.csv", content=b"", raw_rows=HARD_CSV_RAW_ROWS)
    ctx = await DetectHeaderHandler(
        llm_strategy=StubLLMStrategy(error=RuntimeError("api down")),
        fallback_strategy=HeaderFallbackStrategy(),
    ).handle(ctx)
    ctx = await MapColumnsHandler().handle(ctx)
    ctx = await NormalizeRecordHandler().handle(ctx)
    ctx = await ValidateRecordHandler().handle(ctx)

    junk = next(record for record in ctx.records if record.row_index == 10)
    assert junk.status == "rejected"
    assert junk.data is None

    usd_row = next(record for record in ctx.records if record.row_index == 18)
    assert usd_row.status == "warning"
    assert "usd_converted_to_mxn" in usd_row.warnings
    assert usd_row.data is not None
    assert usd_row.data.value_mxn == pytest.approx(490000.0)
