"""CareCue HTTP service.

The browser records speech and turns it into text. This process accepts that
text. It does not store or transcribe audio.
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy import text

from app import __version__
from app.api.routes import router
from app.config import Settings, get_settings
from app.database import build_session_factory
from app.errors import AppError, PayloadTooLarge
from app.logging_config import configure_logging
from app.models import Base
from app.schemas import HealthOut
from app.seed import seed_if_needed

import logging

logger = logging.getLogger("saathnote")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)
    engine, session_factory = build_session_factory(settings)
    Base.metadata.create_all(engine)
    with session_factory() as db:
        seed_if_needed(db)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        app.state.engine.dispose()

    app = FastAPI(
        title="CareCue API",
        version=__version__,
        debug=False,
        lifespan=lifespan,
        description=(
            "Shift-handover API for a fictional home-care demo. "
            "Send recognised speech as text. Responses that should be read aloud "
            "include speak_text. This service does not transcribe audio and it is "
            "not a medical device."
        ),
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_body_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origin_list(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )
    app.include_router(router)
    app.add_api_route("/health", health, methods=["GET"], response_model=HealthOut, tags=["health"])

    dist = Path(__file__).resolve().parents[1] / "web" / "dist"
    index = dist / "index.html"
    serve_ui = settings.serve_ui or bool(os.environ.get("VERCEL"))
    frontend = getattr(app, "frontend", None)
    if serve_ui and index.is_file() and callable(frontend):
        frontend("/", directory=str(dist), fallback="index.html")
    elif serve_ui and index.is_file():
        _mount_ui(app, dist, index)
    else:
        @app.get("/", include_in_schema=False)
        def root():
            return {
                "service": "CareCue",
                "health": "/health",
                "docs": "/docs",
                "api": "/api/v1",
            }

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException):
        codes = {404: "not_found", 405: "method_not_allowed"}
        message = exc.detail if isinstance(exc.detail, str) else "The request could not be completed."
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": codes.get(exc.status_code, "http_error"),
                    "message": message,
                    "speak_text": message,
                    "details": {},
                }
            },
        )

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError):
        logger.info(
            "app_error code=%s status=%s path=%s",
            exc.code,
            exc.status_code,
            request.url.path,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "speak_text": exc.speak_text,
                    "details": exc.details,
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError):
        fields = [
            {
                "loc": [str(part) for part in err.get("loc", [])],
                "message": err.get("msg", "Invalid value"),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "The request is invalid.",
                    "speak_text": "The request is invalid.",
                    "details": {"fields": fields},
                }
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception):
        logger.error("unhandled_error type=%s path=%s", exc.__class__.__name__, request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": "Something went wrong while handling the request.",
                    "speak_text": "Something went wrong. Please try again.",
                    "details": {},
                }
            },
        )

    return app


def _mount_ui(app: FastAPI, dist: Path, index: Path) -> None:
    """Serve the built frontend from the same origin as the API."""
    root = dist.resolve()

    @app.get("/", include_in_schema=False)
    def spa_index():
        return FileResponse(index)

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/") or full_path in {
            "health",
            "docs",
            "redoc",
            "openapi.json",
        }:
            raise StarletteHTTPException(status_code=404, detail="Not found.")
        candidate = (dist / full_path).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            raise StarletteHTTPException(status_code=404, detail="Not found.") from None
        if candidate.is_file():
            return FileResponse(candidate)
        if "." in Path(full_path).name:
            raise StarletteHTTPException(status_code=404, detail="Not found.")
        return FileResponse(index)


def health(request: Request):
    try:
        with request.app.state.session_factory() as db:
            db.execute(text("SELECT 1"))
    except Exception:
        logger.error("health_check_failed")
        return JSONResponse(
            status_code=503,
            content={
                "error": {
                    "code": "database_unavailable",
                    "message": "The database is not reachable.",
                    "speak_text": "The database is not reachable.",
                    "details": {},
                }
            },
        )
    return {"status": "ok", "database": "ok", "service": "CareCue"}


class BodyLimitMiddleware:
    def __init__(self, app, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {key.decode("latin1").lower(): value.decode("latin1") for key, value in scope.get("headers", [])}
        announced = headers.get("content-length")
        if announced and announced.isdigit() and int(announced) > self.max_bytes:
            await _too_large()(scope, receive, send)
            return
        total = 0

        async def limited_receive():
            nonlocal total
            message = await receive()
            if message["type"] == "http.request":
                total += len(message.get("body") or b"")
                if total > self.max_bytes:
                    raise PayloadTooLarge()
            return message

        try:
            await self.app(scope, limited_receive, send)
        except PayloadTooLarge:
            await _too_large()(scope, receive, send)


def _too_large() -> JSONResponse:
    return JSONResponse(
        status_code=413,
        content={
            "error": {
                "code": "payload_too_large",
                "message": "The request body is too large.",
                "speak_text": "That request is too large.",
                "details": {},
            }
        },
    )


def __getattr__(name: str):
    if name == "app":
        application = create_app()
        globals()["app"] = application
        return application
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
