"""The one exception type; the server turns it into an API error response."""


class LocalAPIError(Exception):
    """An API error: HTTP status, Anthropic error type and a message."""

    def __init__(self, status: int, type: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.type = type
        self.message = message


def bad_request(message: str) -> LocalAPIError:
    """A 400 invalid_request_error, the API's error for bad input."""
    return LocalAPIError(400, "invalid_request_error", message)
