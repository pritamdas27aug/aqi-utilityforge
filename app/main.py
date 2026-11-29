"""FastAPI application assembly for UtilityForge."""

from __future__ import annotations

import logging
import secrets
from collections.abc import Awaitable, Callable

from database import initialize_database
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import APP_VERSION, BASE_DIR, WEB_DIR
from app.routers import routers
from app.state import (
    CSRF_COOKIE,
    SECURITY_HEADERS,
    _allowed_hosts,
    _allowed_origins,
    _normalize_host,
    _set_csrf_cookie,
    logger,
)

load_dotenv(BASE_DIR / ".env")
initialize_database()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

app = FastAPI(title="UtilityForge API", version=APP_VERSION, docs_url="/api/docs")
app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")


@app.exception_handler(Exception)
async def unhandled_request_error(request: Request, error: Exception) -> JSONResponse:
    """Log unexpected failures without echoing internals to the browser."""
    logger.exception("Unhandled request error: %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "The server could not complete this request. Check the server log and try again."},
    )


@app.middleware("http")
async def protect_requests(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Validate browser boundaries, CSRF, and baseline response security headers."""
    forwarded_host = request.headers.get("x-forwarded-host", "").split(",")[0].strip()
    host = _normalize_host(forwarded_host or request.headers.get("host", ""))
    internal_check = request.url.path == "/api/health" or (request.url.path == "/" and request.method == "HEAD")
    if not internal_check and host not in _allowed_hosts():
        return JSONResponse(
            status_code=400,
            content={"detail": "This host is not allowed. Open UtilityForge at http://127.0.0.1:8000."},
        )

    if request.url.path.startswith("/api/") and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = request.headers.get("origin", "").strip().rstrip("/").casefold()
        if origin and origin not in _allowed_origins():
            return JSONResponse(status_code=403, content={"detail": "This request came from an unexpected origin."})
        cookie_token = request.cookies.get(CSRF_COOKIE, "")
        header_token = request.headers.get("x-csrf-token", "")
        if not cookie_token or not header_token or not secrets.compare_digest(cookie_token, header_token):
            return JSONResponse(
                status_code=403,
                content={"detail": "This page needs to be refreshed before submitting. Please reload and try again."},
            )

    response = await call_next(request)
    if request.url.path == "/" and not request.cookies.get(CSRF_COOKIE):
        _set_csrf_cookie(response)
    for header, value in SECURITY_HEADERS.items():
        response.headers.setdefault(header, value)
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/favicon.ico", include_in_schema=False)
def legacy_favicon() -> Response:
    """Silence the default browser favicon probe; the real icon is linked in index.html."""
    return Response(status_code=204)


@app.get("/.well-known/appspecific/com.chrome.devtools.json", include_in_schema=False)
def chrome_devtools_probe() -> Response:
    """Chrome DevTools probes this path when open; return no content instead of a 404."""
    return Response(status_code=204)


@app.get("/sw.js", include_in_schema=False)
def service_worker() -> FileResponse:
    """Serve the notification service worker with root scope permission."""
    return FileResponse(
        WEB_DIR / "sw.js",
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
    )


for router in routers:
    app.include_router(router)
