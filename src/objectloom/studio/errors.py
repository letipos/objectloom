"""Sanitized, browser-safe errors for the local Studio adapter."""


class StudioError(Exception):
    """An error whose message is safe to return to the local browser."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
