import logging


def configure_pipeline_logging(level: int = logging.INFO) -> None:
    """Ensure mincaai.pipeline logs are visible when running under uvicorn."""
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")

    pipeline_logger = logging.getLogger("mincaai.pipeline")
    pipeline_logger.setLevel(level)

    if not pipeline_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(formatter)
        pipeline_logger.addHandler(handler)
        pipeline_logger.propagate = False

    # force=True re-applies root config even if uvicorn already configured logging
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(message)s", force=True)
