"""Centralized domain exceptions and FastAPI handler registration.

Preserves FastAPI's canonical ``{"detail": ...}`` payload shape (supporting
both plain strings and structured ``{"code": ..., "message": ...}`` dicts) so
existing Frontend error handlers continue to work without envelope changes.
"""

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


class DomainError(Exception):
    """Base domain exception converted deterministically into an HTTP response."""

    default_status_code: int = status.HTTP_400_BAD_REQUEST
    default_detail: Any = "Yêu cầu không hợp lệ."

    def __init__(
        self,
        detail: Any | None = None,
        *,
        status_code: int | None = None,
        code: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        resolved_status = status_code if status_code is not None else self.default_status_code
        resolved_detail = detail if detail is not None else self.default_detail
        if code is not None and isinstance(resolved_detail, str):
            resolved_detail = {"code": code, "message": resolved_detail}
        super().__init__(str(resolved_detail))
        self.status_code = resolved_status
        self.detail = resolved_detail
        self.headers = dict(headers) if headers else None


class NotFoundError(DomainError):
    default_status_code = status.HTTP_404_NOT_FOUND
    default_detail = "Không tìm thấy tài nguyên yêu cầu."


class ForbiddenError(DomainError):
    default_status_code = status.HTTP_403_FORBIDDEN
    default_detail = "Bạn không có quyền thực hiện thao tác này."


class ConflictError(DomainError):
    default_status_code = status.HTTP_409_CONFLICT
    default_detail = "Trạng thái dữ liệu hiện tại không cho phép thực hiện thao tác này."


class ValidationDomainError(DomainError):
    default_status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    default_detail = "Dữ liệu đầu vào không hợp lệ."


class RateLimitExceededError(DomainError):
    default_status_code = status.HTTP_429_TOO_MANY_REQUESTS
    default_detail = "Bạn đang thao tác quá nhanh. Vui lòng thử lại sau ít giây."

    def __init__(
        self,
        message: str | None = None,
        *,
        retry_after_seconds: int = 60,
        code: str = "RATE_LIMITED",
    ) -> None:
        retry_val = max(1, int(retry_after_seconds))
        super().__init__(
            {
                "code": code,
                "message": message or self.default_detail,
                "retry_after_seconds": retry_val,
            },
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(retry_val)},
        )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def handle_domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=exc.headers,
        )
