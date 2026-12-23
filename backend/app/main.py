import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import (
    admin,
    applications,
    billing,
    auth,
    chat,
    health,
    jobs,
    notifications,
    profiles,
)
from app.core.config import settings


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Migrations have already run (see Dockerfile CMD), so the tables
    # exist. Both steps are idempotent across restarts/redeploys.
    from app.db.session import SessionLocal

    with SessionLocal() as db:
        # RBAC catalog + system roles + single super admin. Runs
        # before env/demo admin bootstrap so those become super
        # only when no super admin exists yet.
        from app.services.rbac_service import ensure_rbac_seed

        ensure_rbac_seed(db)

        from app.services.billing_service import ensure_plans

        ensure_plans(db)
        if settings.admin_email and settings.admin_password:
            from app.services.admin_service import ensure_admin_from_env

            ensure_admin_from_env(db)
        if settings.seed_demo_data:
            from app.services.seed_service import seed_demo_data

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

# Reject oversized request bodies before routing/multipart parsing.
# The CV upload is the only legitimately large body (2 MB file plus
# multipart overhead); every other API payload is small JSON. This is
# a pure ASGI middleware that counts bytes as they stream in, so
# chunked bodies without a Content-Length header are capped too —
# Starlette would otherwise spool an unbounded multipart upload to
# disk before the route handler ever runs.
MAX_CV_REQUEST_BYTES = 2 * 1024 * 1024 + 64 * 1024
MAX_JSON_REQUEST_BYTES = 256 * 1024


class BodySizeLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http"
            or scope.get("method") not in {"POST", "PUT", "PATCH"}
            or not scope.get("path", "").startswith("/api/")
        ):
            await self.app(scope, receive, send)
            return
        is_cv = scope["path"] == "/api/candidate/cv"
        limit = MAX_CV_REQUEST_BYTES if is_cv else MAX_JSON_REQUEST_BYTES
        detail = "CV must be at most 2 MB" if is_cv else "Request body too large"

        # Fast path: honest Content-Length already over the limit.
        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length")
        if declared is not None:
            try:
                if int(declared) > limit:
                    await JSONResponse(
                        status_code=413, content={"detail": detail}
                    )(scope, receive, send)
                    return
            except ValueError:
                pass

        # Stream-count the body (covers chunked encoding), buffering
        # at most `limit` bytes, then replay it to the application.
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            body += message.get("body", b"")
            if len(body) > limit:
                await JSONResponse(
                    status_code=413, content={"detail": detail}
                )(scope, receive, send)
                return
            if not message.get("more_body"):
                break

        replayed = False

        async def replay_receive():
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": bytes(body)}
            return await receive()

        await self.app(scope, replay_receive, send)


app.add_middleware(BodySizeLimitMiddleware)


app.include_router(health.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(profiles.router, prefix="/api")
app.include_router(jobs.router, prefix="/api")
app.include_router(applications.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(notifications.router, prefix="/api")
app.include_router(billing.router, prefix="/api")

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
