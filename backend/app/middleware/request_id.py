
import logging
import re
import time
import uuid

from app.core.logging_config import request_id_var


logger = logging.getLogger("app.http")

REQUEST_ID_PATTERN = re.compile(
    r"^[a-fA-F0-9-]{1,64}$"
)


class RequestIDMiddleware:
    """ASGI middleware for request correlation."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):

        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))

        incoming_id = headers.get(
            b"x-request-id",
            b""
        ).decode("ascii", errors="ignore")

        if (
            incoming_id
            and REQUEST_ID_PATTERN.fullmatch(incoming_id)
        ):
            request_id = incoming_id
        else:
            request_id = str(uuid.uuid4())

        token = request_id_var.set(request_id)

        scope.setdefault("state", {})[
            "request_id"
        ] = request_id

        start_time = time.perf_counter()
        status_code = 500

        async def send_with_request_id(message):

            nonlocal status_code

            if message["type"] == "http.response.start":

                status_code = message["status"]

                response_headers = [
                    (key, value)
                    for key, value in message.get("headers", [])
                    if key.lower() != b"x-request-id"
                ]

                response_headers.append(
                    (
                        b"x-request-id",
                        request_id.encode("ascii")
                    )
                )

                message["headers"] = response_headers

            await send(message)

        try:

            await self.app(
                scope,
                receive,
                send_with_request_id
            )


        finally:

            duration_ms = round(
                (time.perf_counter() - start_time) * 1000,
                2
            )

            logger.info(
                "HTTP request completed",
                extra={
                    "component": "http",
                    "method": scope["method"],
                    "path": scope["path"],
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                }
            )

            request_id_var.reset(token)
