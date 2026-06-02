from app.logging.pipeline_logger import PipelineLogger
from app.pipeline.context import PipelineContext
from app.schemas.extract_response import ExtractResponse, Summary

log = PipelineLogger("BuildResponseHandler")


class BuildResponseHandler:
    async def handle(self, ctx: PipelineContext) -> PipelineContext:
        if ctx.header_detection is None:
            log.fail("header_detection is missing from context")
            raise ValueError("BuildResponseHandler requires header_detection")

        summary = Summary(
            total_rows=len(ctx.records),
            valid=sum(1 for record in ctx.records if record.status == "valid"),
            warning=sum(1 for record in ctx.records if record.status == "warning"),
            rejected=sum(1 for record in ctx.records if record.status == "rejected"),
        )

        ctx.response = ExtractResponse(
            header_detection=ctx.to_header_detection_schema(),
            records=ctx.records,
            summary=summary,
        )
        log.success(
            "built response method=%s total_rows=%d",
            ctx.header_detection.method,
            summary.total_rows,
        )
        return ctx
