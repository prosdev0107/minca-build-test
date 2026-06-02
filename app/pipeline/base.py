from typing import Protocol, runtime_checkable

from app.logging.pipeline_logger import PipelineLogger
from app.pipeline.context import PipelineContext

log = PipelineLogger("ExtractPipeline")


class PipelineError(Exception):
    """Expected pipeline failure mapped to an HTTP error by the route."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


@runtime_checkable
class Handler(Protocol):
    async def handle(self, ctx: PipelineContext) -> PipelineContext: ...


class ExtractPipeline:
    def __init__(self, handlers: list[Handler]) -> None:
        self._handlers = handlers

    async def run(self, ctx: PipelineContext) -> PipelineContext:
        log.info("starting pipeline for file=%s", ctx.filename)
        for handler in self._handlers:
            handler_name = type(handler).__name__
            handler_log = PipelineLogger(handler_name)
            handler_log.info("started")
            try:
                ctx = await handler.handle(ctx)
            except PipelineError as exc:
                handler_log.fail("%s", exc.detail)
                raise
            except Exception as exc:
                handler_log.fail("unexpected error: %s", exc)
                raise
            handler_log.success("completed")
        log.success("pipeline finished for file=%s", ctx.filename)
        return ctx
