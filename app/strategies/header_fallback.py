from app.logging.pipeline_logger import PipelineLogger
from app.pipeline.base import PipelineError
from app.pipeline.context import ColumnMapping, HeaderDetectionResult, PipelineContext, SecondaryHeader
from app.strategies.header_fallback_scoring import find_header_candidates

log = PipelineLogger("HeaderFallbackStrategy")


class HeaderFallbackStrategy:
    async def detect(self, ctx: PipelineContext) -> HeaderDetectionResult:
        if not ctx.raw_rows:
            log.fail("no raw rows to analyze")
            raise PipelineError(422, "Could not detect header row")

        candidates = find_header_candidates(ctx.raw_rows)
        if not candidates:
            log.fail("no header candidates found in %d rows", len(ctx.raw_rows))
            raise PipelineError(422, "Could not detect header row")

        primary = candidates[0]
        secondary = [
            SecondaryHeader(
                row_index=candidate.row_index,
                column_mapping=ColumnMapping(mapping=dict(candidate.mapping)),
            )
            for candidate in candidates[1:]
        ]

        log.success(
            "detected header at row_index=%d confidence=%.2f mapped_columns=%d secondary_headers=%d",
            primary.row_index,
            primary.confidence,
            len(primary.mapping),
            len(secondary),
        )

        return HeaderDetectionResult(
            row_index=primary.row_index,
            method="fallback",
            confidence=primary.confidence,
            column_mapping=ColumnMapping(mapping=dict(primary.mapping)),
            secondary_headers=secondary,
        )
