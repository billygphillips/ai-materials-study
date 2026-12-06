"""Request body size limit, as plain ASGI middleware (it runs before FastAPI parses a body)."""

from __future__ import annotations

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class BodySizeLimitMiddleware:
    """Answer 413 to a request whose body is bigger than `max_bytes`.

    Two checks: the declared `Content-Length` (refused before reading anything) and, because
    a client may send a chunked body or lie about the length, a running count of the bytes
    actually received.
    """

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None and (not declared.isdigit() or int(declared) > self.max_bytes):
            await self._too_large(scope, receive, send)
            return

        received = 0
        too_large = False
        answered = False  # True once the real response (ours or the app's) has started

        async def counting_receive() -> Message:
            nonlocal received, too_large
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    # Do not raise here: FastAPI turns any error while reading the body into
                    # a 400. Remember it, stop the body, and replace the app's response.
                    too_large = True
                    return {"type": "http.request", "body": b"", "more_body": False}
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal answered
            if too_large:
                if not answered:
                    answered = True
                    await self._too_large(scope, receive, send)
                return  # drop whatever the app tries to send (it saw a cut-off body)
            if message["type"] == "http.response.start":
                answered = True
            await send(message)

        await self.app(scope, counting_receive, guarded_send)
        if too_large and not answered:
            await self._too_large(scope, receive, send)

    async def _too_large(self, scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse(
            status_code=413,
            content={"detail": f"request body is larger than {self.max_bytes} bytes"},
        )
        await response(scope, receive, send)
