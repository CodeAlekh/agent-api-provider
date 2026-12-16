import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from claude_local.core import create_message
from claude_local.errors import LocalAPIError

app = FastAPI(title="claude-local")


def error_response(status: int, type: str, message: str) -> JSONResponse:
    """The Anthropic error shape: {"type": "error", "error": {"type": ..., "message": ...}}."""
    return JSONResponse(status_code=status, content={"type": "error", "error": {"type": type, "message": message}})


@app.exception_handler(LocalAPIError)
def handle_local_api_error(request: Request, exc: LocalAPIError) -> JSONResponse:
    return error_response(exc.status, exc.type, exc.message)


@app.exception_handler(RequestValidationError)
def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    return error_response(400, "invalid_request_error", "The request body is not valid JSON")


@app.post("/v1/messages")
def messages(body: dict) -> dict:
    """The Messages API endpoint. A plain def: create_message blocks on a subprocess."""
    return create_message(body)


def main() -> None:
    """Entry point for `uv run claude-local`: localhost only, never 0.0.0.0."""
    uvicorn.run(app, host="127.0.0.1", port=8787)
