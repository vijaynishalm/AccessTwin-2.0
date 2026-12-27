"""Emit only predefined application events and numeric HTTP metadata."""
import json
import logging
from datetime import datetime, timezone


class EventFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        status = getattr(record, "status_code", None)
        return json.dumps({
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "event": "http_response",
            "status_code": status if type(status) is int else None,
        })


def response_logger(level: str) -> logging.Logger:
    # Each application owns its handler and leaves server/root logging alone.
    logger = logging.Logger("accesstwin.http", level)
    handler = logging.StreamHandler()
    handler.setFormatter(EventFormatter())
    logger.addHandler(handler)
    return logger
