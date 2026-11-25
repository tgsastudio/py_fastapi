from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from app.api.errors import register_exception_handlers
from app.api.health import router as health_router
from app.api.middleware import RequestContextMiddleware
from app.api.openapi import API_DESCRIPTION, OPENAPI_TAGS
from app.api.v1.router import api_router
from app.core.config import settings
from app.core.logging import configure_logging
from app.db.session import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    redis = Redis.from_url(settings.redis_url.get_secret_value(), decode_responses=True)
    app.state.redis = redis
    try:
        await redis.ping()
        yield
    finally:
        with suppress(Exception):
            # types-redis stub 尚未包含 aclose
            await redis.aclose()  # type: ignore[attr-defined]
        await engine.dispose()


def create_app() -> FastAPI:
    configure_logging()

    docs_url = "/docs" if settings.is_local else None
    redoc_url = "/redoc" if settings.is_local else None
    openapi_url = "/openapi.json" if settings.is_local else None

    app = FastAPI(
        title=settings.app_name,
        summary="E-commerce backend API",
        description=API_DESCRIPTION,
        version="0.1.0",
        openapi_tags=OPENAPI_TAGS,
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
        lifespan=lifespan,
        swagger_ui_parameters={
            "persistAuthorization": True,
            "displayRequestDuration": True,
            "filter": True,
        },
    )

    app.add_middleware(RequestContextMiddleware)
    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["X-Request-ID"],
        )

    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(api_router)

    @app.get("/", include_in_schema=False)
    async def root():
        return {"message": "Hello FastAPI你好?"}

    return app


app = create_app()
