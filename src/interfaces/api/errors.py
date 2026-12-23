"""Central mapping from domain errors to consistent HTTP responses."""

from collections.abc import Awaitable, Callable

import structlog
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from src.domain.errors import (
    BranchApprovalError,
    CardBlockedError,
    CardNotFoundError,
    ConfigError,
    DomainError,
    InvalidInputError,
    InvalidProjectDirectoryError,
    InvalidTransitionError,
    PlanNotFoundError,
    PlanSelectionError,
    PlanStateError,
    ProjectNotFoundError,
    RunNotCancellableError,
    RunNotFoundError,
    WorkingTreeDirtyError,
)

HttpErrorHandler = Callable[[Request, Exception], Awaitable[JSONResponse]]
logger = structlog.get_logger("kumido.api.errors")


def _log_domain_error(request: Request, exc: Exception, status_code: int) -> None:
    context: dict[str, str | int] = {
        "error_type": type(exc).__name__,
        "status_code": status_code,
        "method": request.method,
        "path": request.url.path,
    }
    for attribute in ("project_id", "card_id", "run_id", "plan_id"):
        value = getattr(exc, attribute, None)
        if value is not None:
            context[attribute] = str(value)
    if status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
        logger.error("api.domain_error", error=str(exc), **context)
    else:
        logger.warning("api.request_rejected", error=str(exc), **context)


def _handler(status_code: int) -> HttpErrorHandler:
    async def handle(request: Request, exc: Exception) -> JSONResponse:
        _log_domain_error(request, exc, status_code)
        return JSONResponse(status_code=status_code, content={"detail": str(exc)})

    return handle


def register_exception_handlers(app: FastAPI) -> None:
    """Register handlers translating domain errors into HTTP status codes."""
    mappings: dict[type[Exception], int] = {
        ProjectNotFoundError: status.HTTP_404_NOT_FOUND,
        CardNotFoundError: status.HTTP_404_NOT_FOUND,
        RunNotFoundError: status.HTTP_404_NOT_FOUND,
        PlanNotFoundError: status.HTTP_404_NOT_FOUND,
        PlanStateError: status.HTTP_409_CONFLICT,
        PlanSelectionError: status.HTTP_400_BAD_REQUEST,
        InvalidTransitionError: status.HTTP_409_CONFLICT,
        CardBlockedError: status.HTTP_409_CONFLICT,
        RunNotCancellableError: status.HTTP_409_CONFLICT,
        BranchApprovalError: status.HTTP_409_CONFLICT,
        WorkingTreeDirtyError: status.HTTP_409_CONFLICT,
        InvalidProjectDirectoryError: status.HTTP_400_BAD_REQUEST,
        InvalidInputError: status.HTTP_422_UNPROCESSABLE_CONTENT,
        ConfigError: status.HTTP_500_INTERNAL_SERVER_ERROR,
        DomainError: status.HTTP_500_INTERNAL_SERVER_ERROR,
    }
    for error_type, status_code in mappings.items():
        app.add_exception_handler(error_type, _handler(status_code))
