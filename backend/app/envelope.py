from __future__ import annotations

from typing import Any

from app.models.schemas import Envelope, ErrorDetail, SourceRef, WarningMessage


def ok(
    data: Any,
    *,
    sources: list[SourceRef] | None = None,
    warnings: list[WarningMessage] | None = None,
) -> Envelope:
    return Envelope(
        status="ok",
        data=data,
        sources=sources or [],
        warnings=warnings or [],
        error=None,
    )


def partial(
    data: Any,
    *,
    sources: list[SourceRef] | None = None,
    warnings: list[WarningMessage] | None = None,
) -> Envelope:
    return Envelope(
        status="partial",
        data=data,
        sources=sources or [],
        warnings=warnings or [],
        error=None,
    )


def error(
    code: str,
    message: str,
    *,
    sources: list[SourceRef] | None = None,
    warnings: list[WarningMessage] | None = None,
) -> Envelope:
    return Envelope(
        status="error",
        data=None,
        sources=sources or [],
        warnings=warnings or [],
        error=ErrorDetail(code=code, message=message),
    )
