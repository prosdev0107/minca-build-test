import pytest

from app.handlers.detect_header import DetectHeaderHandler
from app.handlers.extract_source import ExtractSourceHandler
from app.pipeline.context import ColumnMapping, HeaderDetectionResult, PipelineContext
from app.strategies.header_fallback import HeaderFallbackStrategy
from app.strategies.header_llm_models import (
    LLMColumnMappingEntry,
    LLMHeaderDetectionError,
    LLMHeaderDetectionResponse,
    LLMSecondaryHeaderBlock,
    to_header_detection_result,
)
from app.strategies.prompts.header_detection import (
    HEADER_DETECTION_SYSTEM_PROMPT,
    build_header_detection_user_message,
)

SAMPLE_DATA = __import__("pathlib").Path(__file__).resolve().parents[2] / "sample_data"


def _columns(*pairs: tuple[int, str]) -> list[LLMColumnMappingEntry]:
    return [LLMColumnMappingEntry(column_index=index, canonical_field=field) for index, field in pairs]


class StubLLMStrategy:
    def __init__(self, result: HeaderDetectionResult | None = None, error: Exception | None = None):
        self._result = result
        self._error = error

    async def detect(self, ctx: PipelineContext) -> HeaderDetectionResult:
        if self._error is not None:
            raise self._error
        assert self._result is not None
        return self._result


class GarbageLLMStrategy:
    async def detect(self, ctx: PipelineContext) -> HeaderDetectionResult:
        raise LLMHeaderDetectionError(
            "LLM returned invalid header mapping",
            reason="validation_failed",
        )


class EmptyOutputLLMStrategy:
    async def detect(self, ctx: PipelineContext) -> HeaderDetectionResult:
        raise LLMHeaderDetectionError(
            "LLM returned empty columns list",
            reason="empty_output",
        )


def test_system_prompt_lists_canonical_fields():
    assert "vin" in HEADER_DETECTION_SYSTEM_PROMPT
    assert "secondary_headers" in HEADER_DETECTION_SYSTEM_PROMPT
    assert "NIV" in HEADER_DETECTION_SYSTEM_PROMPT


def test_user_message_includes_row_indices():
    raw_rows = [["VIN", "Brand"], ["ABC", "Toyota"]]
    message = build_header_detection_user_message(raw_rows)
    assert '"index": 0' in message
    assert "VIN" in message


def test_to_header_detection_result_easy_csv():
    raw_rows = [
        ["VIN", "Plate", "Brand", "Model", "Year", "Insured Value (MXN)", "Use"],
        ["1HGBH41JXMN109186", "ABC-123-A", "Toyota", "Hilux", "2020", "420000", "Particular"],
    ]
    response = LLMHeaderDetectionResponse(
        header_row_index=0,
        confidence=0.95,
        columns=_columns(
            (0, "vin"),
            (1, "plate"),
            (2, "brand"),
            (3, "model"),
            (4, "year"),
            (5, "value_mxn"),
            (6, "use"),
        ),
    )

    result = to_header_detection_result(response, raw_rows)

    assert result.method == "llm"
    assert result.row_index == 0
    assert result.column_mapping.mapping[0] == "vin"


def test_to_header_detection_result_rejects_invalid_field():
    with pytest.raises(Exception):
        LLMColumnMappingEntry(column_index=0, canonical_field="not_a_field")


@pytest.mark.asyncio
async def test_detect_header_handler_uses_llm_when_successful():
    llm_result = HeaderDetectionResult(
        row_index=0,
        method="llm",
        confidence=0.9,
        column_mapping=ColumnMapping(mapping={0: "vin"}),
    )
    handler = DetectHeaderHandler(
        llm_strategy=StubLLMStrategy(result=llm_result),
        fallback_strategy=HeaderFallbackStrategy(),
    )
    ctx = PipelineContext(filename="easy.csv", content=b"x", raw_rows=[["VIN"], ["abc"]])

    result_ctx = await handler.handle(ctx)

    assert result_ctx.header_detection is not None
    assert result_ctx.header_detection.method == "llm"


@pytest.mark.asyncio
async def test_detect_header_handler_falls_back_when_llm_returns_garbage():
    content = (SAMPLE_DATA / "easy.csv").read_bytes()
    ctx = PipelineContext(filename="easy.csv", content=content)
    ctx = await ExtractSourceHandler().handle(ctx)

    handler = DetectHeaderHandler(
        llm_strategy=GarbageLLMStrategy(),
        fallback_strategy=HeaderFallbackStrategy(),
    )

    result_ctx = await handler.handle(ctx)

    assert result_ctx.header_detection.method == "fallback"
    assert result_ctx.header_detection.row_index == 0


@pytest.mark.asyncio
async def test_detect_header_handler_falls_back_when_llm_returns_empty_output():
    content = (SAMPLE_DATA / "easy.csv").read_bytes()
    ctx = PipelineContext(filename="easy.csv", content=content)
    ctx = await ExtractSourceHandler().handle(ctx)

    handler = DetectHeaderHandler(
        llm_strategy=EmptyOutputLLMStrategy(),
        fallback_strategy=HeaderFallbackStrategy(),
    )

    result_ctx = await handler.handle(ctx)

    assert result_ctx.header_detection.method == "fallback"
    assert result_ctx.header_detection.row_index == 0
    assert result_ctx.header_detection.column_mapping.mapping[0] == "vin"


@pytest.mark.asyncio
async def test_detect_header_handler_falls_back_when_llm_fails():
    content = (SAMPLE_DATA / "easy.csv").read_bytes()
    ctx = PipelineContext(filename="easy.csv", content=content)
    ctx = await ExtractSourceHandler().handle(ctx)

    handler = DetectHeaderHandler(
        llm_strategy=StubLLMStrategy(error=RuntimeError("api down")),
        fallback_strategy=HeaderFallbackStrategy(),
    )

    result_ctx = await handler.handle(ctx)

    assert result_ctx.header_detection is not None
    assert result_ctx.header_detection.method == "fallback"
    assert result_ctx.header_detection.row_index == 0
    assert result_ctx.header_detection.column_mapping.mapping[0] == "vin"
    assert result_ctx.header_detection.column_mapping.mapping[6] == "use"


def test_to_header_detection_result_hard_csv_secondary_header():
    raw_rows = [
        ["meta"],
        [],
        ["NIV", "Placa", "Marca", "Modelo", "Año", "Valor Asegurado MXN", "Uso"],
        ["vin1", "p1", "Toyota", "Yaris", "2021", "100", "Particular"],
        ["--- Página 2 / Page 2 ---"],
        ["VIN", "Plate", "Make", "Model", "Year", "Insured Value", "Vehicle Use"],
        ["vin2", "p2", "Ford", "Escape", "2022", "200", "Particular"],
    ]
    response = LLMHeaderDetectionResponse(
        header_row_index=2,
        confidence=0.88,
        columns=_columns(
            (0, "vin"),
            (1, "plate"),
            (2, "brand"),
            (3, "model"),
            (4, "year"),
            (5, "value_mxn"),
            (6, "use"),
        ),
        secondary_headers=[
            LLMSecondaryHeaderBlock(
                row_index=5,
                columns=_columns(
                    (0, "vin"),
                    (1, "plate"),
                    (2, "brand"),
                    (3, "model"),
                    (4, "year"),
                    (5, "value_mxn"),
                    (6, "use"),
                ),
            )
        ],
    )

    result = to_header_detection_result(response, raw_rows)

    assert result.row_index == 2
    assert len(result.secondary_headers) == 1
    assert result.secondary_headers[0].row_index == 5
