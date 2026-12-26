"""FastAPI application: authentication, moderation and usage tracking."""

import logging
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import Settings, get_settings
from .database import MongoStore
from .models import Health, ModerationResult, TokenCreate, TokenCreated, TokenInfo, UsageRecord
from .moderation import HeuristicEngine
from .service import InvalidImageError, moderate

logger = logging.getLogger(__name__)
bearer = HTTPBearer(auto_error=False)


async def current_token(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> dict:
    token = (
        await request.app.state.store.find_token(credentials.credentials) if credentials else None
    )
    if token is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Missing or invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return token


async def admin_token(token: Annotated[dict, Depends(current_token)]) -> dict:
    if not token["is_admin"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin access required")
    return token


CurrentToken = Annotated[dict, Depends(current_token)]
AdminToken = Annotated[dict, Depends(admin_token)]


def create_app(store=None, engine=None, settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests pass in their own store and engine."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.store = store or MongoStore(
            settings.mongodb_url.get_secret_value(), settings.database_name
        )
        await app.state.store.start()
        if settings.admin_token and settings.admin_token.get_secret_value():
            await app.state.store.ensure_admin(settings.admin_token.get_secret_value())
        else:
            logger.warning("ADMIN_TOKEN is not set, so no admin token was registered")
        yield
        app.state.store.close()

    app = FastAPI(
        title="Image Moderation API",
        description="Token-secured image checks with a replaceable moderation engine.",
        version="2.0.0",
        lifespan=lifespan,
    )
    app.state.engine = engine or HeuristicEngine()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.get("/health", response_model=Health, tags=["health"])
    async def health(request: Request):
        try:
            await request.app.state.store.ping()
        except Exception:
            logger.exception("Database health check failed")
            return JSONResponse(
                {"status": "degraded", "database": "unavailable"},
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Health(status="ok", database="ok")

    @app.get("/auth/me", response_model=TokenInfo, tags=["tokens"])
    async def who_am_i(token: CurrentToken):
        return token

    @app.post("/auth/tokens", response_model=TokenCreated, status_code=201, tags=["tokens"])
    async def create_token(body: TokenCreate, request: Request, _: AdminToken):
        secret, info = await request.app.state.store.create_token(body.name, body.is_admin)
        return {**info, "token": secret}

    @app.get("/auth/tokens", response_model=list[TokenInfo], tags=["tokens"])
    async def list_tokens(request: Request, _: AdminToken):
        return await request.app.state.store.list_tokens()

    @app.delete("/auth/tokens/{token_id}", status_code=204, tags=["tokens"])
    async def delete_token(token_id: str, request: Request, _: AdminToken):
        if not await request.app.state.store.delete_token(token_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Token not found")

    @app.post("/moderate", response_model=ModerationResult, tags=["moderation"])
    async def moderate_image(file: UploadFile, request: Request, token: CurrentToken):
        limit = settings.max_image_size_mb * 1024 * 1024
        data = await file.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(
                413,
                f"File is larger than {settings.max_image_size_mb} MB",
            )
        try:
            # Decoding and scoring use the CPU, so they run off the event loop.
            result = await run_in_threadpool(
                moderate,
                data,
                request.app.state.engine,
                settings.risk_threshold,
                settings.max_image_pixels,
            )
        except InvalidImageError as error:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error

        await request.app.state.store.record_usage(
            token["id"],
            "moderate",
            {"bytes": len(data), "is_safe": result.is_safe, "sha256": result.image_sha256},
        )
        return result

    @app.get("/usage", response_model=list[UsageRecord], tags=["usage"])
    async def my_usage(
        request: Request, token: CurrentToken, limit: Annotated[int, Query(ge=1, le=500)] = 100
    ):
        return await request.app.state.store.usage(token["id"], limit)

    @app.get("/usage/{token_id}", response_model=list[UsageRecord], tags=["usage"])
    async def token_usage(
        token_id: str,
        request: Request,
        _: AdminToken,
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
    ):
        return await request.app.state.store.usage(token_id, limit)

    return app
