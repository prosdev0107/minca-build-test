from app.handlers.validate_record_logic import validate_records
from app.logging.pipeline_logger import PipelineLogger
from app.pipeline.context import PipelineContext

log = PipelineLogger("ValidateRecordHandler")


class ValidateRecordHandler:
    async def handle(self, ctx: PipelineContext) -> PipelineContext:
        if ctx.header_detection is None:
            log.warning("no header detection result, skipping validation")
            ctx.records = []
            return ctx

        header_confidence = ctx.header_detection.confidence
        ctx.records = validate_records(ctx.normalized_records, header_confidence)
        valid = sum(1 for r in ctx.records if r.status == "valid")
        warning = sum(1 for r in ctx.records if r.status == "warning")
        rejected = sum(1 for r in ctx.records if r.status == "rejected")
        log.success(
            "validated %d records (valid=%d warning=%d rejected=%d)",
            len(ctx.records),
            valid,
            warning,
            rejected,
        )
        return ctx
