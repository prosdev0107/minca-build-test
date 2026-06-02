from typing import Protocol, runtime_checkable

from app.logging.pipeline_logger import PipelineLogger
from app.pipeline.base import PipelineError
from app.pipeline.context import HeaderDetectionResult, PipelineContext
from app.strategies.header_llm_models import LLMHeaderDetectionError

log = PipelineLogger("DetectHeaderHandler")


@runtime_checkable
class HeaderDetectionStrategy(Protocol):
    async def detect(self, ctx: PipelineContext) -> HeaderDetectionResult: ...


class DetectHeaderHandler:
    def __init__(
        self,
        llm_strategy: HeaderDetectionStrategy | None = None,
        fallback_strategy: HeaderDetectionStrategy | None = None,
    ) -> None:
        self._llm_strategy = llm_strategy
        self._fallback_strategy = fallback_strategy

    def _log_primary_failed(self, reason: str, detail: str) -> None:
        log.fallback(
            "primary failed — switching to fallback reason=%s detail=%s",
            reason,
            detail,
        )

    async def handle(self, ctx: PipelineContext) -> PipelineContext:
        fallback_reason: str | None = None
        fallback_detail: str | None = None

        if self._llm_strategy is not None:
            log.info("attempting primary header detection (LLM)")
            try:
                ctx.header_detection = await self._llm_strategy.detect(ctx)
                log.success(
                    "using primary (LLM) header detection row_index=%d confidence=%.2f method=%s",
                    ctx.header_detection.row_index,
                    ctx.header_detection.confidence,
                    ctx.header_detection.method,
                )
                return ctx
            except PipelineError:
                raise
            except LLMHeaderDetectionError as exc:
                fallback_reason = exc.reason
                fallback_detail = str(exc)
                self._log_primary_failed(fallback_reason, fallback_detail)
            except Exception as exc:
                fallback_reason = f"unexpected_error:{type(exc).__name__}"
                fallback_detail = str(exc)
                self._log_primary_failed(fallback_reason, fallback_detail)

        if self._fallback_strategy is not None:
            log.info(
                "attempting fallback header detection (llm_fallback_reason=%s)",
                fallback_reason or "primary_not_configured",
            )
            ctx.header_detection = await self._fallback_strategy.detect(ctx)
            log.success(
                "using fallback header detection row_index=%d confidence=%.2f secondary_headers=%d llm_fallback_reason=%s",
                ctx.header_detection.row_index,
                ctx.header_detection.confidence,
                len(ctx.header_detection.secondary_headers),
                fallback_reason or "n/a",
            )
            return ctx

        log.fail(
            "primary failed and no fallback strategy configured reason=%s detail=%s",
            fallback_reason or "unknown",
            fallback_detail or "unknown",
        )
        raise RuntimeError(
            "Header detection failed: no LLM result and no fallback strategy configured"
        )
