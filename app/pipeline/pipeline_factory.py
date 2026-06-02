from app.handlers.build_response import BuildResponseHandler
from app.handlers.detect_header import DetectHeaderHandler
from app.handlers.extract_source import ExtractSourceHandler
from app.handlers.map_columns import MapColumnsHandler
from app.handlers.normalize_record import NormalizeRecordHandler
from app.handlers.validate_record import ValidateRecordHandler
from app.pipeline.base import ExtractPipeline
from app.strategies.header_fallback import HeaderFallbackStrategy
from app.strategies.header_llm import HeaderLLMStrategy


def create_extract_pipeline() -> ExtractPipeline:
    return ExtractPipeline(
        handlers=[
            ExtractSourceHandler(),
            DetectHeaderHandler(
                llm_strategy=HeaderLLMStrategy(),
                fallback_strategy=HeaderFallbackStrategy(),
            ),
            MapColumnsHandler(),
            NormalizeRecordHandler(),
            ValidateRecordHandler(),
            BuildResponseHandler(),
        ]
    )
