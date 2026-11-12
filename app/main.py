from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis

from app.api.routes.items import router as items_router
from app.core.config import settings
from app.db.session import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    app.state.redis = redis
    try:
        await redis.ping()
        yield
    finally:
        await redis.aclose()
        await engine.dispose()


app = FastAPI(title="FastAPI CRUD Example", lifespan=lifespan)
app.include_router(items_router)


@app.get("/")
def root():
    return {"message": "Hello FastAPI你好?"}
