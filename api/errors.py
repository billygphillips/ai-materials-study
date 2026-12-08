"""An HTTP error that carries a stable code next to its message.

The message (`detail`) is for people and may be reworded. A client that has to act on an
error (for example, forget a session that can never be resumed) goes by `code` instead.
The body is `{"detail": "...", "code": "..."}`.
"""

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse


class CodedHTTPException(HTTPException):
    def __init__(self, status_code: int, detail: str, code: str) -> None:
        super().__init__(status_code=status_code, detail=detail)
        self.code = code


async def coded_http_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, CodedHTTPException)
    return JSONResponse(
        status_code=exc.status_code, content={"detail": exc.detail, "code": exc.code}
    )
