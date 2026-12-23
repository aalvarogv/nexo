from fastapi import APIRouter

from app.agents.api import router as agents_router
from app.agents.florentino.routes import router as florentino_router
from app.agents.mourinho.routes import router as mourinho_router
from app.agents.pat.routes import router as pat_router
from app.api.routes import habits, health, login, private, tasks, users, utils
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
api_router.include_router(tasks.router)
api_router.include_router(habits.router)
api_router.include_router(health.router)
api_router.include_router(pat_router)
api_router.include_router(florentino_router)
api_router.include_router(mourinho_router)
api_router.include_router(agents_router)


if settings.FASTAPI_ENV == "development":
    api_router.include_router(private.router)
