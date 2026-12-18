"""Bound streamed request bodies before multipart parsing."""
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse


class UploadLimitMiddleware:
    def __init__(self, app, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        path = scope["path"]
        limit = self.max_bytes if path == "/api/invoices/extract" else 4096 if path == "/api/access/login" else None
        if limit is None:
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        try:
            length = int(headers.get(b"content-length", b"0"))
            if length < 0:
                raise ValueError
        except ValueError:
            return await JSONResponse({"error": {"code": "INVALID_REQUEST", "message": "Invalid request length."}}, status_code=400)(scope, receive, send)
        if length > limit:
            return await JSONResponse({"error": {"code": "FILE_TOO_LARGE", "message": "Request exceeds the size limit."}}, status_code=413)(scope, receive, send)
        size = 0

        async def bounded_receive():
            nonlocal size
            message = await receive()
            if message["type"] == "http.request":
                size += len(message.get("body", b""))
                if size > limit:
                    raise HTTPException(413, "Request exceeds the size limit.")
            return message

        await self.app(scope, bounded_receive, send)
