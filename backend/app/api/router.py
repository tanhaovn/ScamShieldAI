from fastapi import APIRouter

from backend.app.api.routers import admin, auth, devices, feedback, history, scans, system
from backend.app.api.routers import media
from backend.app.api.routers import email
from backend.app.api.routers import incidents
from backend.app.api.routers import accounts
from backend.app.api.routers import research

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(scans.router)
api_router.include_router(media.router)
api_router.include_router(email.router)
api_router.include_router(incidents.router)
api_router.include_router(history.router)
api_router.include_router(feedback.router)
api_router.include_router(devices.router)
api_router.include_router(admin.router)
api_router.include_router(accounts.router)
api_router.include_router(research.router)
api_router.include_router(system.router)
