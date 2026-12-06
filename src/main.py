"""Application entry point for MatchMate."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

from src.common.database import check_database
from src.common.error_handlers import register_error_handlers
from src.common.http_telemetry import RequestTelemetryMiddleware
from src.common.metrics import render_metrics
from src.modules.auth.dependencies import (
    provide_auth_service,
    provide_token_issuer,
)
from src.modules.auth.middleware import JwtMiddleware
from src.modules.auth.rate_limits import AuthRateLimits
from src.modules.auth.routers.auth import create_auth_router, create_login_router
from src.modules.catalog.routers.venues import router as venue_router
from src.modules.discovery.routers.sessions import router as discovery_router
from src.modules.matching.routers.requests import router as matching_router
from src.modules.sessions.routers.participations import router as participation_router
from src.modules.sessions.routers.sessions import router as session_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.auth_rate_limits = AuthRateLimits()
    yield


app = FastAPI(
    title="MatchMate",
    version="0.0.1",
    description="MatchMate Phase 1 backend.",
    lifespan=lifespan,
)
app.state.auth_rate_limits = AuthRateLimits()
app.add_middleware(JwtMiddleware)
app.add_middleware(RequestTelemetryMiddleware)

register_error_handlers(app)

app.include_router(create_auth_router(provide_auth_service))
app.include_router(
    create_login_router(
        provide_auth_service,
        provide_token_issuer,
    )
)
app.include_router(discovery_router)
app.include_router(venue_router)
app.include_router(matching_router)
app.include_router(session_router)
app.include_router(participation_router)


@app.get("/health", tags=["Technical"], summary="Application liveness")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready", include_in_schema=False)
def readiness() -> dict[str, str]:
    check_database()
    return {"status": "ready"}


@app.get("/metrics", include_in_schema=False)
def metrics() -> PlainTextResponse:
    return PlainTextResponse(render_metrics(), media_type="text/plain; version=0.0.4")
