class AppError(Exception):
    """Expected failure returned to the client as a structured error."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        speak_text: str | None = None,
        details: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.speak_text = speak_text or message
        self.details = details or {}


class PayloadTooLarge(Exception):
    """Raised by the body-limit middleware before a route runs."""
