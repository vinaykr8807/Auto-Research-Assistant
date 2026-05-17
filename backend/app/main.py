import logging
import traceback
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.requests import Request

from app.api.routes import router
from app.core.config import settings
from app.db.database import init_db


logger = logging.getLogger(__name__)
BASE_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIR = BASE_DIR.parent / "frontend"
ASSETS_DIR = FRONTEND_DIR / "assets"
ERROR_LOG_PATH = BASE_DIR / "data" / "server_errors.log"

app = FastAPI(title=settings.app_name, version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup() -> None:
    await init_db()


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=jsonable_encoder({
            "detail": "Request validation failed.",
            "errors": exc.errors(),
        }),
    )


@app.exception_handler(ResponseValidationError)
async def response_validation_exception_handler(request: Request, exc: ResponseValidationError) -> JSONResponse:
    _write_error_log(request, exc)
    return JSONResponse(
        status_code=500,
        content=jsonable_encoder({
            "detail": "Backend response validation failed.",
            "error_type": type(exc).__name__,
            "errors": exc.errors(),
        }),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled application error on %s %s", request.method, request.url.path)
    _write_error_log(request, exc)
    message = str(exc).strip()
    detail = f"{type(exc).__name__}: {message[:500]}" if message else type(exc).__name__
    return JSONResponse(
        status_code=500,
        content={"detail": detail, "error_log": str(ERROR_LOG_PATH)},
    )


def _write_error_log(request: Request, exc: Exception) -> None:
    ERROR_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    trace = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    entry = (
        f"\n[{datetime.utcnow().isoformat()}Z] {request.method} {request.url.path}\n"
        f"{trace}\n"
    )
    with ERROR_LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(entry)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name}


app.include_router(router, prefix="/api")

if ASSETS_DIR.exists():
    app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")


@app.get("/", include_in_schema=False)
async def serve_index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/{page_name}.html", include_in_schema=False)
async def serve_page(page_name: str) -> FileResponse:
    page = FRONTEND_DIR / f"{page_name}.html"
    if page.exists():
        return FileResponse(page)
    return FileResponse(FRONTEND_DIR / "index.html")
