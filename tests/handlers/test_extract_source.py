from pathlib import Path

import pytest

from app.handlers.extract_source import ExtractSourceHandler
from app.pipeline.base import PipelineError
from app.pipeline.context import PipelineContext
from app.pipeline.pipeline_factory import create_extract_pipeline
from app.strategies.header_llm_models import LLMHeaderDetectionError

SAMPLE_DATA = Path(__file__).resolve().parents[2] / "sample_data"


@pytest.mark.asyncio
async def test_read_easy_csv():
    content = (SAMPLE_DATA / "easy.csv").read_bytes()
    ctx = PipelineContext(filename="easy.csv", content=content)
    ctx = await ExtractSourceHandler().handle(ctx)

    assert len(ctx.raw_rows) == 11
    assert ctx.raw_rows[0][0] == "VIN"


@pytest.mark.asyncio
async def test_read_hard_csv_variable_width_rows():
    content = (SAMPLE_DATA / "hard.csv").read_bytes()
    ctx = PipelineContext(filename="hard.csv", content=content)
    ctx = await ExtractSourceHandler().handle(ctx)

    assert len(ctx.raw_rows) >= 20
    assert ctx.raw_rows[0][0].startswith("Aseguradora")
    assert ctx.raw_rows[2][0] == "NIV"
    assert ctx.raw_rows[14][0] == "VIN"


@pytest.mark.asyncio
async def test_read_latin1_encoded_csv():
    content = "Marca,Modelo,Año\nTOYOTA,HILUX,2020\n".encode("latin-1")
    ctx = PipelineContext(filename="latin1.csv", content=content)
    ctx = await ExtractSourceHandler().handle(ctx)

    assert ctx.encoding in {"latin-1", "ISO-8859-1", "Windows-1252", "utf-8"}
    assert ctx.raw_rows[0][2] == "Año"
    assert ctx.raw_rows[1][0] == "TOYOTA"


@pytest.mark.asyncio
async def test_empty_csv_raises_422():
    ctx = PipelineContext(filename="empty.csv", content=b"   \n  \n")
    with pytest.raises(PipelineError) as exc_info:
        await ExtractSourceHandler().handle(ctx)
    assert exc_info.value.status_code == 422


@pytest.mark.asyncio
async def test_invalid_xlsx_raises_422_not_500():
    ctx = PipelineContext(filename="bad.xlsx", content=b"not an xlsx file")
    with pytest.raises(PipelineError) as exc_info:
        await ExtractSourceHandler().handle(ctx)
    assert exc_info.value.status_code == 422


@pytest.mark.asyncio
async def test_read_medium_xlsx_if_present():
    medium_path = SAMPLE_DATA / "medium.xlsx"
    if not medium_path.exists():
        pytest.skip("medium.xlsx not present in sample_data")

    ctx = PipelineContext(filename="medium.xlsx", content=medium_path.read_bytes())
    ctx = await ExtractSourceHandler().handle(ctx)
    assert len(ctx.raw_rows) > 0
