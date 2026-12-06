"""
main.py — Punto de entrada del backend FastAPI para el sistema de Culling IA.
Orquestador modularizado que monta los routers REST consumidos por el proceso principal de Electron.
"""
import os
import re
import hmac
import logging
import numpy as np

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from routers import system, culling, bursts, export, media, advanced, setup, tools

# Re-exportaciones de funciones para compatibilidad con tests existentes
from routers.culling import _run_culling_pipeline

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="AI Culling Backend", version="3.3.0")

# S-1: CORS restringido a orígenes locales válidos
ALLOWED_ORIGIN_REGEX = r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=ALLOWED_ORIGIN_REGEX,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "app://-",
        "file://",
        "null",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# S-1: Middleware de seguridad (Token local y protección anti-rebinding)
@app.middleware("http")
async def security_middleware(request: Request, call_next):
    api_token = os.environ.get("GUTOFLOW_API_TOKEN", "")

    # 1. Validar Origin si está presente
    origin = request.headers.get("origin")
    if origin:
        is_allowed = (
            re.fullmatch(ALLOWED_ORIGIN_REGEX, origin) is not None
            or origin in ("app://-", "file://", "null")
            or origin.startswith("app://")
            or origin.startswith("file://")
        )
        if not is_allowed:
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "Origen no permitido"}
            )

    if request.method == "OPTIONS":
        return await call_next(request)

    # 2. Si GUTOFLOW_API_TOKEN está activo en el proceso (Electron), validar token
    if api_token and request.url.path not in ("/health", "/docs", "/openapi.json"):
        token_hdr = request.headers.get("x-api-token") or ""
        token_qry = request.query_params.get("token") or ""
        if not (hmac.compare_digest(token_hdr, api_token) or hmac.compare_digest(token_qry, api_token)):
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "No autorizado: token inválido o ausente"}
            )

    return await call_next(request)


@app.on_event("startup")
def startup_event():
    from services.app_paths import log_paths
    log_paths()
    from services.thumbnail_store import auto_cleanup_cache
    try:
        auto_cleanup_cache(30)
        logger.info("Caché de miniaturas de más de 30 días limpiada de forma automática.")
    except Exception as e:
        logger.error(f"Error en auto-limpieza de caché: {e}")


# --- Montaje de Routers ---
app.include_router(system.router)
app.include_router(culling.router)
app.include_router(bursts.router)
app.include_router(export.router)
app.include_router(media.router)
app.include_router(advanced.router)
app.include_router(setup.router)
app.include_router(tools.router, prefix="/tools", tags=["Tools"])


# Delegación dinámica de atributos para compatibilidad con tests (evita desincronización por reasignación)
def __getattr__(name: str):
    if name == "_job_state":
        return culling._job_state
    if name == "_thumbnail_cache":
        return media._thumbnail_cache
    if name == "_thumbnail_duel_cache":
        return media._thumbnail_duel_cache
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")
