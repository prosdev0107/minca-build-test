import logging


class PipelineLogger:
    """Structured logger that prefixes messages with a handler or component name."""

    _base_logger = logging.getLogger("mincaai.pipeline")

    def __init__(self, name: str) -> None:
        self._name = name

    def _prefix(self, level: str, message: str) -> str:
        return f"[{self._name}] {level}: {message}"

    def debug(self, message: str, *args: object) -> None:
        self._base_logger.debug(f"[{self._name}] {message}", *args)

    def info(self, message: str, *args: object) -> None:
        self._base_logger.info(f"[{self._name}] {message}", *args)

    def warning(self, message: str, *args: object) -> None:
        self._base_logger.warning(f"[{self._name}] {message}", *args)

    def error(self, message: str, *args: object) -> None:
        self._base_logger.error(f"[{self._name}] {message}", *args)

    def success(self, message: str, *args: object) -> None:
        self._base_logger.info(self._prefix("success", message), *args)

    def fail(self, message: str, *args: object) -> None:
        self._base_logger.error(self._prefix("fail", message), *args)

    def fallback(self, message: str, *args: object) -> None:
        self._base_logger.warning(self._prefix("fallback", message), *args)
