import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app import auth
from app.api import jobs
from app.config import get_settings
from app.services import autopilot

logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop = autopilot.start() if get_settings().autopilot else None
    yield
    if stop:
        stop.set()


app = FastAPI(title="JobPilot", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def same_site_only(request: Request, call_next):
    """Changes are accepted only from our own pages, so another website cannot click for me."""
    if request.method not in ("GET", "HEAD") and request.headers.get("origin") != get_settings().frontend_url:
        return JSONResponse({"detail": "Request came from another site"}, 403)
    return await call_next(request)


@app.get("/api/health")
def health():
    return {"ok": True}


app.include_router(auth.router)
app.include_router(jobs.router)
