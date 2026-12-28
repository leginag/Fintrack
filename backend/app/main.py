"""FastAPI app: API routers, auth middleware, scheduler lifecycle, static SPA."""
import logging
import mimetypes
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from . import db
from .auth import AuthMiddleware
from .routers import admin, holdings, owners, portfolio, prices

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

STATIC_DIR = Path(os.environ.get("STATIC_DIR", Path(__file__).parent.parent / "static"))

# Slim Docker images may lack an OS-level MIME map, and Python < 3.13 doesn't
# know .webmanifest itself — without this the manifest is served as text/plain
# and mobile browsers won't install the PWA in standalone mode.
mimetypes.add_type("application/manifest+json", ".webmanifest")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    scheduler = None
    if os.environ.get("FINTRACK_NO_SCHEDULER") != "1":
        from .services.scheduler import create_scheduler

        scheduler = create_scheduler()
        scheduler.start()
    app.state.scheduler = scheduler
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


app = FastAPI(title="Fintrack", lifespan=lifespan)
app.add_middleware(AuthMiddleware)

app.include_router(portfolio.router, prefix="/api")
app.include_router(owners.router, prefix="/api")
app.include_router(prices.router, prefix="/api")
app.include_router(holdings.router, prefix="/api")
app.include_router(admin.router, prefix="/api")

if STATIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
