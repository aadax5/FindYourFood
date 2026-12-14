from asyncio import timeout
from collections import OrderedDict
from ipaddress import IPv6Address, ip_address
from math import ceil
from time import monotonic

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.config import Settings


LIMITED_ROUTES = {
    ("GET", "/api/v1/locations/nearby"),
    ("POST", "/api/v1/combos/generate"),
    ("POST", "/api/v1/routes/walking"),
}
MAX_TRACKED_CLIENTS = 4096
BODY_READ_TIMEOUT_SECONDS = 15


def client_key(scope: Scope, headers: Headers, source: str) -> str:
    if source == "render":
        # For public Render web services, Cloudflare overwrites this header.
        # Never use a caller-supplied X-Forwarded-For chain.
        values = headers.getlist("cf-connecting-ip")
        if len(values) == 1 and "%" not in values[0]:
            try:
                address = ip_address(values[0].strip())
                if isinstance(address, IPv6Address) and address.ipv4_mapped:
                    address = address.ipv4_mapped
                return str(address)
            except ValueError:
                pass
        return "unidentified"
    client = scope.get("client")
    return client[0] if client else "unidentified"


class RequestLimits:
    def __init__(self, app: ASGIApp, settings: Settings):
        self.app = app
        self.settings = settings
        self.windows: OrderedDict[str, tuple[float, int]] = OrderedDict()

    def retry_after(self, key: str) -> int | None:
        now = monotonic()
        while self.windows:
            oldest, (expiry, _) = next(iter(self.windows.items()))
            if expiry > now:
                break
            del self.windows[oldest]

        window = self.windows.get(key)
        if window is None:
            if len(self.windows) >= MAX_TRACKED_CLIENTS:
                expiry, _ = next(iter(self.windows.values()))
                return ceil(expiry - now)
            self.windows[key] = (now + self.settings.rate_limit_window_seconds, 1)
        else:
            expiry, count = window
            if count >= self.settings.rate_limit_requests:
                return ceil(expiry - now)
            self.windows[key] = (expiry, count + 1)
        return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/api/v1/"):
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        method = scope["method"]
        if (method, scope["path"]) in LIMITED_ROUTES:
            key = client_key(scope, headers, self.settings.rate_limit_client_ip_source)
            retry_after = self.retry_after(key)
            if retry_after is not None:
                await JSONResponse(
                    {"detail": "Too many requests. Please wait and try again."},
                    status_code=429, headers={"Retry-After": str(retry_after)},
                )(scope, receive, send)
                return

        if method != "POST":
            await self.app(scope, receive, send)
            return

        limit = self.settings.max_request_body_bytes
        too_large = JSONResponse({"detail": "Request body is too large."}, status_code=413)
        declared = headers.get("content-length", "")
        if declared.isascii() and declared.isdecimal():
            # Compare decimal strings before conversion so oversized headers stay bounded.
            digits = declared.lstrip("0") or "0"
            if (len(digits), digits) > (len(str(limit)), str(limit)):
                await too_large(scope, receive, send)
                return

        body = bytearray()
        try:
            async with timeout(BODY_READ_TIMEOUT_SECONDS):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    chunk = message.get("body", b"")
                    oversized = len(body) + len(chunk) > limit
                    if oversized:
                        break
                    body.extend(chunk)
                    if not message.get("more_body", False):
                        break
        except TimeoutError:
            await JSONResponse({"detail": "Request body timed out. Try again."}, status_code=408)(scope, receive, send)
            return
        if oversized:
            await too_large(scope, receive, send)
            return

        delivered = False

        async def replay():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)
