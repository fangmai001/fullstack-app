import logging

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from .config import get_settings
from .routers import auth, files, health, notes

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

settings = get_settings()
dev = not settings.is_production

app = FastAPI(
    title="fullstack-app",
    docs_url="/api/docs" if dev else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if dev else None,
)

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@app.middleware("http")
async def require_x_requested_with(request: Request, call_next):
    """CSRF 防護：會改變資料的請求必須帶 X-Requested-With（跨站表單無法自訂 header）。"""
    if request.method in UNSAFE_METHODS and not request.headers.get("x-requested-with"):
        return JSONResponse(status_code=403, content={"detail": "缺少 X-Requested-With header"})
    return await call_next(request)


api = APIRouter(prefix="/api")
api.include_router(health.router)
api.include_router(auth.router)
api.include_router(files.router)
api.include_router(notes.router)
app.include_router(api)
