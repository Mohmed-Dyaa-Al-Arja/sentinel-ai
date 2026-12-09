from fastapi import APIRouter

from app.api.v1.endpoints import (admin, assistant, auth, findings, members, projects, reports, scans,
                                  settings, sso, system)

api_router = APIRouter()
for m in (auth, sso, projects, scans, findings, reports, settings, system, members, admin, assistant):
    api_router.include_router(m.router)
