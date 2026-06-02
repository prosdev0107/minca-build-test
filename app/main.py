import logging

from fastapi import FastAPI, File, HTTPException, UploadFile

from app.logging.config import configure_pipeline_logging
from app.logging.pipeline_logger import PipelineLogger
from app.pipeline.base import PipelineError
from app.pipeline.context import PipelineContext
from app.pipeline.pipeline_factory import create_extract_pipeline
from app.schemas.extract_response import ExtractResponse

configure_pipeline_logging(logging.INFO)

log = PipelineLogger("ExtractEndpoint")

app = FastAPI(title="MincaAI Fleet Extractor", version="0.1.0")
extract_pipeline = create_extract_pipeline()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/extract", response_model=ExtractResponse)
async def extract(file: UploadFile = File(...)) -> ExtractResponse:
    filename = file.filename or "upload"
    log.info("received upload filename=%s content_type=%s", filename, file.content_type)

    content = await file.read()
    ctx = PipelineContext(
        filename=filename,
        content=content,
        content_type=file.content_type,
    )

    try:
        ctx = await extract_pipeline.run(ctx)
    except PipelineError as exc:
        log.fail("pipeline error status=%d detail=%s", exc.status_code, exc.detail)
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except Exception as exc:
        log.fail("unexpected error: %s", exc)
        raise HTTPException(
            status_code=422,
            detail=f"Failed to process uploaded file: {exc}",
        ) from exc

    if ctx.response is None:
        log.fail("pipeline completed without a response")
        raise HTTPException(status_code=500, detail="Pipeline did not produce a response")

    log.success(
        "extract complete filename=%s method=%s total_rows=%d",
        filename,
        ctx.response.header_detection.method,
        ctx.response.summary.total_rows,
    )
    return ctx.response
