from app.handlers.normalize_record_logic import normalize_mapped_rows
from app.logging.pipeline_logger import PipelineLogger
from app.pipeline.context import PipelineContext

log = PipelineLogger("NormalizeRecordHandler")


class NormalizeRecordHandler:
    async def handle(self, ctx: PipelineContext) -> PipelineContext:
        ctx.normalized_records = normalize_mapped_rows(ctx.mapped_rows)
        warning_count = sum(1 for r in ctx.normalized_records if r.normalization_warnings)
        log.success(
            "normalized %d records (%d with normalization warnings)",
            len(ctx.normalized_records),
            warning_count,
        )
        return ctx
