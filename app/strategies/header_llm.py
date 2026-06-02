from openai import AsyncOpenAI

from app.config import settings
from app.logging.pipeline_logger import PipelineLogger
from app.pipeline.context import HeaderDetectionResult, PipelineContext
from app.strategies.header_llm_models import (
    LLMHeaderDetectionError,
    LLMHeaderDetectionResponse,
    to_header_detection_result,
)
from app.strategies.prompts.header_detection import (
    HEADER_DETECTION_SYSTEM_PROMPT,
    build_header_detection_user_message,
)

log = PipelineLogger("HeaderLLMStrategy")


class HeaderLLMStrategy:
    def __init__(
        self,
        client: AsyncOpenAI | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        self._model = model or settings.openai_model
        self._timeout_seconds = timeout_seconds or settings.openai_timeout_seconds
        self._client = client

    def _fail(self, reason: str, message: str, *args: object) -> None:
        log.fail("primary failed — reason=%s: " + message, reason, *args)

    def _get_client(self) -> AsyncOpenAI:
        if self._client is not None:
            return self._client

        if not settings.openai_api_key:
            self._fail("missing_api_key", "OPENAI_API_KEY is not configured")
            raise LLMHeaderDetectionError(
                "OPENAI_API_KEY is not configured",
                reason="missing_api_key",
            )

        return AsyncOpenAI(
            api_key=settings.openai_api_key,
            timeout=self._timeout_seconds,
        )

    async def detect(self, ctx: PipelineContext) -> HeaderDetectionResult:
        if not ctx.raw_rows:
            self._fail("empty_input", "no raw rows to analyze")
            raise LLMHeaderDetectionError("no raw rows to analyze", reason="empty_input")

        log.info("calling OpenAI model=%s with %d rows", self._model, len(ctx.raw_rows))
        client = self._get_client()
        user_message = build_header_detection_user_message(ctx.raw_rows)

        try:
            completion = await client.chat.completions.parse(
                model=self._model,
                temperature=0,
                response_format=LLMHeaderDetectionResponse,
                messages=[
                    {"role": "system", "content": HEADER_DETECTION_SYSTEM_PROMPT},
                    {"role": "user", "content": user_message},
                ],
            )
        except Exception as exc:
            self._fail("api_error", "OpenAI API call failed: %s", exc)
            raise LLMHeaderDetectionError(
                f"OpenAI API call failed: {exc}",
                reason="api_error",
            ) from exc

        if not completion.choices:
            self._fail("empty_response", "OpenAI returned no choices")
            raise LLMHeaderDetectionError(
                "OpenAI returned no choices",
                reason="empty_response",
            )

        message = completion.choices[0].message
        parsed = message.parsed
        if parsed is None:
            raw_content = (message.content or "").strip()
            self._fail(
                "empty_output",
                "OpenAI returned unparseable or empty content raw_content=%r",
                raw_content[:200],
            )
            raise LLMHeaderDetectionError(
                "OpenAI returned empty or unparseable content",
                reason="empty_output",
            )

        if not parsed.columns:
            self._fail("empty_output", "OpenAI returned empty columns list")
            raise LLMHeaderDetectionError(
                "LLM returned empty columns list",
                reason="empty_output",
            )

        try:
            result = to_header_detection_result(parsed, ctx.raw_rows)
        except LLMHeaderDetectionError:
            raise

        if not result.column_mapping.mapping:
            self._fail("empty_output", "validated result has empty column mapping")
            raise LLMHeaderDetectionError(
                "LLM produced empty column mapping after validation",
                reason="empty_output",
            )

        log.success(
            "primary detected header at row_index=%d confidence=%.2f mapped_columns=%d secondary_headers=%d",
            result.row_index,
            result.confidence,
            len(result.column_mapping.mapping),
            len(result.secondary_headers),
        )
        return result
