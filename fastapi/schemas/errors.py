"""Standardized error response envelope (API-03).

All error responses return:
{
    "error": "MACHINE_READABLE_CODE",
    "message": "Human-readable description",
    "detail": null | {...}
}
"""
from pydantic import BaseModel


class ErrorEnvelope(BaseModel):
    error: str
    message: str
    detail: dict | None = None


def status_to_code(status: int) -> str:
    """Map HTTP status code to machine-readable error code."""
    return {
        400: "BAD_REQUEST",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        409: "CONFLICT",
        422: "VALIDATION_ERROR",
        429: "RATE_LIMITED",
        500: "INTERNAL_ERROR",
    }.get(status, "ERROR")
