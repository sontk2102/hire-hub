import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import applications, auth, health, jobs, profiles
from app.core.config import settings


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.seed_demo_data:
        # Migrations have already run (see Dockerfile CMD), so the tables
        # exist. Seeding is idempotent across restarts/redeploys.
        from app.db.session import SessionLocal
        from app.services.seed_service import seed_demo_data

        with SessionLocal() as db:
            seed_demo_data(db)
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(profiles.router, prefix="/api")
app.include_router(jobs.router, prefix="/api")
app.include_router(applications.router, prefix="/api")

# In the single-service deployment (see root Dockerfile) the built React
# app is copied into backend/static and served by FastAPI itself, so the
# whole demo lives on one URL with no CORS setup. In local dev the folder
# does not exist and Vite serves the frontend instead.
STATIC_DIR = Path(
    os.environ.get(
        "STATIC_DIR", Path(__file__).resolve().parent.parent / "static"
    )
)

def safe_static_file(full_path: str) -> Path | None:
    """Resolve a request path inside STATIC_DIR, or None if it escapes.

    Without this, encoded paths like %2e%2e%2f..%2fREADME.md would let
    anyone read files outside the built frontend directory.
    """
    if not full_path:
        return None
    static_root = STATIC_DIR.resolve()
    candidate = (static_root / full_path).resolve()
    if candidate.is_relative_to(static_root) and candidate.is_file():
        return candidate
    return None


if (STATIC_DIR / "index.html").exists():
    if (STATIC_DIR / "assets").exists():
        app.mount(
            "/assets",
            StaticFiles(directory=STATIC_DIR / "assets"),
            name="assets",
        )

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = safe_static_file(full_path)
        if candidate is not None:
            return FileResponse(candidate)
        return FileResponse(STATIC_DIR / "index.html")

else:

    @app.get("/")
    def root() -> dict:
        return {"message": "HireHub API", "docs": "/docs"}
