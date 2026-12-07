"""Domain exceptions and consistent FastAPI error envelopes."""

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ErrorEnvelope(BaseModel):
    """Standardized error payload returned by all Recall API endpoints."""

    code: str
    message: str
    details: dict | list | None = None


class RecallError(Exception):
    """Base domain exception for Recall backend errors."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: dict | list | None = None,
    ) -> None:
        """Store error code, user message, HTTP status, and optional details."""
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


def register_exception_handlers(app: FastAPI) -> None:
    """Attach domain and validation exception handlers to the FastAPI app."""

    @app.exception_handler(RecallError)
    async def handle_recall_error(_request: Request, exc: RecallError) -> JSONResponse:
        """Convert domain exceptions into the standard error envelope."""
        payload = ErrorEnvelope(code=exc.code, message=exc.message, details=exc.details)
        return JSONResponse(status_code=exc.status_code, content={"error": payload.model_dump()})

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        """Convert FastAPI validation errors into the standard error envelope."""
        payload = ErrorEnvelope(
            code="VALIDATION_ERROR",
            message="Request validation failed.",
            details=exc.errors(),
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"error": payload.model_dump()},
        )
