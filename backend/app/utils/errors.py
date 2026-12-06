"""Central error types and JSON error handlers."""

from flask import Flask, jsonify
from pydantic import ValidationError
from werkzeug.exceptions import HTTPException


class APIError(Exception):
    """Application-level API error with HTTP status and machine-readable code."""

    def __init__(self, message: str, code: str = "API_ERROR", status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


def register_error_handlers(app: Flask) -> None:
    """Register global JSON error handlers on the Flask app."""

    @app.errorhandler(APIError)
    def handle_api_error(err: APIError):
        return jsonify({"message": err.message, "code": err.code}), err.status_code

    @app.errorhandler(ValidationError)
    def handle_validation_error(err: ValidationError):
        first = err.errors()[0] if err.errors() else {}
        field = ".".join(str(part) for part in first.get("loc", []))
        detail = first.get("msg", "Invalid input")
        msg = f"{field}: {detail}" if field else detail
        return jsonify({"message": msg, "code": "VALIDATION_ERROR"}), 422

    @app.errorhandler(429)
    def handle_rate_limit(err):
        return (
            jsonify(
                {
                    "message": "Too many requests. Please slow down and try again.",
                    "code": "RATE_LIMIT_EXCEEDED",
                }
            ),
            429,
        )

    @app.errorhandler(413)
    def handle_payload_too_large(err):
        return (
            jsonify(
                {
                    "message": "Uploaded file exceeds maximum allowed size.",
                    "code": "PAYLOAD_TOO_LARGE",
                }
            ),
            413,
        )

    @app.errorhandler(HTTPException)
    def handle_http_exception(err: HTTPException):
        code = err.name.upper().replace(" ", "_")
        return jsonify({"message": err.description or err.name, "code": code}), err.code or 500

    @app.errorhandler(Exception)
    def handle_unexpected_error(err: Exception):
        app.logger.exception("Unhandled server exception")
        return (
            jsonify({"message": "Internal server error", "code": "INTERNAL_ERROR"}),
            500,
        )
