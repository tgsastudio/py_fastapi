from fastapi import APIRouter

from app.modules.admin.router import router as admin_auth_router
from app.modules.auth.router import router as auth_router
from app.modules.catalog.router import admin_router as admin_catalog_router
from app.modules.catalog.router import router as catalog_router
from app.modules.inventory.router import router as inventory_router
from app.modules.users.router import router as users_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth_router)
api_router.include_router(admin_auth_router)
api_router.include_router(users_router)
api_router.include_router(catalog_router)
api_router.include_router(admin_catalog_router)
api_router.include_router(inventory_router)
