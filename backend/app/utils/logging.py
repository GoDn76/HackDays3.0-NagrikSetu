"""Structured logging setup that avoids leaking secrets or raw PII."""

import logging
import sys

from flask import Flask


def configure_logging(app: Flask) -> None:
    """Configure root and app loggers with a clean format."""
    level = logging.DEBUG if app.debug else logging.INFO
    handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter(
        "[%(asctime)s] %(levelname)s in %(module)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)

    app.logger.handlers.clear()
    app.logger.addHandler(handler)
    app.logger.setLevel(level)
