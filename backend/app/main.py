from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.services.seed import seed_admin, seed_demo


@asynccontextmanager
async def lifespan(_: FastAPI):
    setup_logging()
    try:
        seed_admin()  # ADMIN_EMAIL / ADMIN_PASSWORD, when set; skipped silently otherwise
        seed_demo()
    except Exception:  # a seed problem must never stop the API from serving
        import logging

        logging.getLogger(__name__).exception("admin seed skipped")
    yield


app = FastAPI(title="Sentinel AI Backend", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_list, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(api_router, prefix="/api/v1")


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}
