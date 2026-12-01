from __future__ import annotations


class AppError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


class NotFoundError(AppError):
    def __init__(self, message: str = "Resource not found") -> None:
        super().__init__("NOT_FOUND", message, 404)


class FullTextUnavailableError(AppError):
    def __init__(self, message: str = "Full text is not available") -> None:
        super().__init__("FULL_TEXT_UNAVAILABLE", message, 409)


class RateLimitedError(AppError):
    def __init__(self, message: str = "The source API rate limit was reached") -> None:
        super().__init__("RATE_LIMITED", message, 429)


class InvalidInputError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__("INVALID_INPUT", message, 422)


class ExtractionFailedError(AppError):
    def __init__(self, message: str = "Extraction failed after one retry") -> None:
        super().__init__("EXTRACTION_FAILED", message, 502)


class UnauthorizedError(AppError):
    def __init__(self, message: str = "Missing or invalid bearer token") -> None:
        super().__init__("UNAUTHORIZED", message, 401)


class IngestionPendingError(Exception):
    def __init__(
        self,
        *,
        paper_id: str,
        job_id: str,
        retry_after_seconds: int,
        message: str = "Ingestion is still running; retry with the job id.",
    ) -> None:
        super().__init__(message)
        self.paper_id = paper_id
        self.job_id = job_id
        self.retry_after_seconds = retry_after_seconds
        self.message = message
