"""Logging (phase G): plain text by default, one JSON object per line with LOG_FORMAT=json (for log search on a host).

The access log is written HERE, not by uvicorn (started with --no-access-log), because uvicorn logs the full URL
including the query string - which would put the 60-second stream ticket and the password-reset token
(/reset-password?token=...) into the logs. This one logs the path only."""
import json
import logging
import sys
import time

from starlette.types import ASGIApp, Receive, Scope, Send

_configured = False


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {"time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"), "level": record.levelname, "logger": record.name,
               "message": record.getMessage()}
        for k in ("method", "path", "status", "ms"):
            if hasattr(record, k):
                out[k] = getattr(record, k)
        if record.exc_info:
            out["exception"] = self.formatException(record.exc_info)
        return json.dumps(out, ensure_ascii=False)


def configure(fmt: str = "text", level: str = "INFO") -> None:
    global _configured
    if _configured:
        return
    _configured = True
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if fmt == "json" else logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)


access = logging.getLogger("maganty.access")
_QUIET = ("/health", "/api/health")


class AccessLog:
    """ASGI middleware: method, PATH (never the query string), status, duration. Works with streaming responses."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http" or scope["path"] in _QUIET:
            return await self.app(scope, receive, send)
        start, status = time.perf_counter(), {"code": 0}

        async def _send(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
            await send(message)
        try:
            await self.app(scope, receive, _send)
        finally:
            ms = int((time.perf_counter() - start) * 1000)
            access.info("%s %s %s %sms", scope["method"], scope["path"], status["code"], ms,
                        extra={"method": scope["method"], "path": scope["path"], "status": status["code"], "ms": ms})
