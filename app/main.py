from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes.items import router as items_router
from app.db.session import engine


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        yield
    finally:
        await engine.dispose()


app = FastAPI(title="FastAPI CRUD Example", lifespan=lifespan)
app.include_router(items_router)


@app.get("/")
def root():
    return {"message": "Hello FastAPI你好?"}
