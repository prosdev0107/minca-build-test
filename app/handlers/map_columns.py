from app.handlers.map_columns_logic import map_rows
from app.logging.pipeline_logger import PipelineLogger
from app.pipeline.context import PipelineContext

log = PipelineLogger("MapColumnsHandler")


class MapColumnsHandler:
    async def handle(self, ctx: PipelineContext) -> PipelineContext:
        if ctx.header_detection is None:
            log.warning("no header detection result, skipping column mapping")
            ctx.mapped_rows = []
            return ctx

        ctx.mapped_rows = map_rows(ctx.raw_rows, ctx.header_detection)
        log.success("mapped %d data rows", len(ctx.mapped_rows))
        return ctx
