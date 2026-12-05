from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from database import main_engine, get_main_db, DATA_DIR
from main_models import Base, GlobalUser
from routers import (
    tasks, auth, saas, employees, billing,
    departments, reviews, todos, analytics, audit, integrations, telegram,
    planner, field_visits, general_info, backup,
)
from tenant_auth import resolve_current_user, AVAILABLE_MODULES
from passlib.context import CryptContext
from crypto_utils import encrypt_credential
from sqlalchemy.orm import Session
import os
from dotenv import load_dotenv

# Load environment variables (once)
load_dotenv()

# Ensure all main DB tables exist
Base.metadata.create_all(bind=main_engine)

def _migrate_main_db():
    """create_all() never adds columns to existing tables; add any model column
    missing from an older main.db (organizations, global_users, memberships)."""
    from sqlalchemy import inspect as _inspect, text as _text
    insp = _inspect(main_engine)
    existing_tables = set(insp.get_table_names())
    for table in Base.metadata.sorted_tables:
        if table.name not in existing_tables:
            continue
        have = {c["name"] for c in insp.get_columns(table.name)}
        for col in table.columns:
            if col.name in have:
                continue
            try:
                ctype = col.type.compile(dialect=main_engine.dialect)
            except Exception:
                ctype = "TEXT"
            try:
                with main_engine.begin() as conn:
                    conn.execute(_text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {ctype}'))
                print(f"ℹ️  Main DB migration: added {table.name}.{col.name}")
            except Exception as exc:
                print(f"⚠️  Main DB migration failed for {table.name}.{col.name}: {exc}")

_migrate_main_db()

def ensure_superadmin():
    """Create superadmin account on startup if it doesn't exist."""
    pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
    email = os.getenv("ADMIN_EMAIL", "admin@example.com")
    username = os.getenv("ADMIN_USERNAME", "admin")
    password = os.getenv("ADMIN_PASSWORD", "admin@han")

    db: Session = next(get_main_db())
    try:
        existing = db.query(GlobalUser).filter(GlobalUser.username == username).first()
        if not existing:
            if not password:
                print(
                    "⚠️  ADMIN_PASSWORD env var is not set. Falling back to 'admin123' for local "
                    "development only. Set ADMIN_USERNAME/ADMIN_PASSWORD/SECRET_KEY in your "
                    "environment (e.g. Railway Variables) before deploying to production."
                )
                password = "admin123"
            user = GlobalUser(
                username=username,
                email=email,
                hashed_password=pwd_context.hash(password),
                password_encrypted=encrypt_credential(password),
                is_superuser=True,
                is_active=True
            )
            db.add(user)
            db.commit()
            print(f"✅ Superadmin created: {username}")
        else:
            # Railway variable is the source of truth for the master login:
            # changing ADMIN_PASSWORD and redeploying rotates it.
            if password and not pwd_context.verify(password, existing.hashed_password or ""):
                existing.hashed_password = pwd_context.hash(password)
                existing.password_encrypted = encrypt_credential(password)
                existing.is_superuser = True
                db.commit()
                print(f"🔑 Superadmin password synced from ADMIN_PASSWORD: {username}")
            print(f"✅ Superadmin already exists: {username}")
    finally:
        db.close()

ensure_superadmin()

app = FastAPI(title="Task Dashboard API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def _unhandled_exception_cors_safe(request: Request, exc: Exception):
    """Any unhandled exception raised inside a route (not just this file's
    own auth middleware) is caught by Starlette's ServerErrorMiddleware,
    which sits OUTSIDE CORSMiddleware — so without this handler, a genuine
    bug in any endpoint would reach the browser as an opaque "blocked by
    CORS policy" failure instead of a visible 500, since the response never
    passes back through CORSMiddleware's header injection. This registers
    ahead of that default behavior and adds the header by hand instead."""
    print(f"⚠️  Unhandled exception on {request.method} {request.url.path}: {exc}")
    response = JSONResponse(status_code=500, content={"detail": "Internal server error"})
    origin = request.headers.get("origin")
    if origin:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Vary"] = "Origin"
    return response

# Paths that never require a bearer token / org membership.
PUBLIC_API_PATHS = {
    "/api/auth/login",
    "/api/auth/forgot-password",
    "/api/auth/reset-password",
    "/api/saas/register",
}
# Path prefixes resolved without requiring an X-Tenant-ID header (platform-
# level or self-info endpoints). Everything else under /api/ needs both a
# valid bearer token AND a tenant the caller is a member of.
NO_TENANT_REQUIRED_PREFIXES = (
    "/api/saas/admin",
    "/api/auth/me",
    "/api/auth/debug",
    "/api/billing/webhook",
)
# Telegram calls this with its own per-org secret in the path, not a bearer
# token — see routers/telegram.py.
UNAUTHENTICATED_PREFIXES = ("/api/telegram/webhook/",)

MODULE_BY_PREFIX = {
    "/api/tasks": "tasks",
    "/api/employees": "employees",
    "/api/departments": "departments",
    "/api/reviews": "reviews",
    "/api/todos": "todos",
    "/api/analytics": "analytics",
    "/api/planner": "planner",
    "/api/field-visits": "field_visits",
    "/api/general-info": "general_info",
}
# planner.export.ics is a token-authenticated public calendar feed (the
# token itself is the auth, like the Telegram webhook secret) — it can't
# carry a bearer token or X-Tenant-ID header since calendar apps just fetch
# a plain URL.
UNAUTHENTICATED_PATH_SUFFIXES_ADDENDUM = ("/planner/export.ics",)

ADMIN_ONLY_PREFIXES = ("/api/audit", "/api/saas/organization", "/api/backup")


def _module_for_path(path: str):
    for prefix, module_key in MODULE_BY_PREFIX.items():
        if path == prefix or path.startswith(f"{prefix}/"):
            return module_key
    return None


def _cors_aware_json_error(request: Request, status_code: int, detail: str) -> JSONResponse:
    """A JSONResponse returned directly from this middleware (short-circuiting
    call_next) does not pass back through CORSMiddleware's response wrapper
    in this Starlette version — verified empirically: a call_next response
    gets Access-Control-Allow-Origin, an early-returned one from inside a
    @app.middleware("http") function does not. So set it by hand here,
    mirroring what CORSMiddleware would have done for this Origin, or every
    401/403 from this middleware (i.e. every login/tenant-membership check)
    would look like a network failure in the browser instead of a clean
    error the frontend can show."""
    response = JSONResponse(status_code=status_code, content={"detail": detail})
    origin = request.headers.get("origin")
    if origin:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Vary"] = "Origin"
    return response


@app.middleware("http")
async def enforce_api_auth(request: Request, call_next):
    path = request.url.path

    if request.method == "OPTIONS" or not path.startswith("/api/"):
        return await call_next(request)

    if path in PUBLIC_API_PATHS or any(path.startswith(p) for p in UNAUTHENTICATED_PREFIXES):
        return await call_next(request)

    if any(path.endswith(s) for s in UNAUTHENTICATED_PATH_SUFFIXES_ADDENDUM):
        return await call_next(request)

    require_tenant = not any(path.startswith(p) for p in NO_TENANT_REQUIRED_PREFIXES)

    try:
        main_db = next(get_main_db())
    except Exception:
        # A transient DB error here (e.g. SQLite briefly locked under
        # concurrent requests) must still get CORS headers, or the browser
        # reports it as an opaque CORS failure instead of a retriable error.
        return _cors_aware_json_error(request, 503, "Temporarily unavailable, please retry")

    try:
        try:
            current_user = resolve_current_user(
                authorization=request.headers.get("authorization"),
                tenant_id=request.headers.get("x-tenant-id"),
                main_db=main_db,
                require_tenant=require_tenant,
            )
        except Exception as exc:
            detail = getattr(exc, "detail", "Unauthorized")
            status_code = getattr(exc, "status_code", 401)
            return _cors_aware_json_error(request, status_code, detail)

        if any(path.startswith(p) for p in ADMIN_ONLY_PREFIXES) and current_user.role != "admin":
            return _cors_aware_json_error(request, 403, "Admin access required")

        required_module = _module_for_path(path)
        if required_module and current_user.role != "admin" and required_module not in current_user.module_access:
            return _cors_aware_json_error(request, 403, "Module access denied")

        request.state.current_user = current_user
        return await call_next(request)
    finally:
        main_db.close()


app.include_router(saas.router, prefix="/api/saas", tags=["saas"])
app.include_router(integrations.router, prefix="/api/saas", tags=["integrations"])
app.include_router(tasks.router, prefix="/api/tasks", tags=["tasks"])
app.include_router(auth.router, prefix="/api")
app.include_router(employees.router, prefix="/api/employees", tags=["employees"])
app.include_router(departments.router, prefix="/api/departments", tags=["departments"])
app.include_router(reviews.router, prefix="/api/reviews", tags=["reviews"])
app.include_router(todos.router, prefix="/api/todos", tags=["todos"])
app.include_router(analytics.router, prefix="/api/analytics", tags=["analytics"])
app.include_router(audit.router, prefix="/api/audit", tags=["audit"])
app.include_router(billing.router, prefix="/api", tags=["billing"])
app.include_router(telegram.router, prefix="/api/telegram", tags=["telegram"])
app.include_router(planner.router, prefix="/api/planner", tags=["planner"])
app.include_router(field_visits.router, prefix="/api/field-visits", tags=["field-visits"])
app.include_router(general_info.router, prefix="/api/general-info", tags=["general-info"])
app.include_router(backup.router, prefix="/api/backup", tags=["backup"])

# Per-tenant uploaded files (task images/attachments, department documents).
# Namespaced by tenant_id so one org's uploads never collide with another's;
# filenames within a tenant folder are random UUIDs, so this directory is not
# meant to be publicly enumerable, only individually link-shareable.
UPLOADS_ROOT = os.path.join(DATA_DIR, "tenant_uploads")
os.makedirs(UPLOADS_ROOT, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOADS_ROOT), name="tenant_uploads")

# Health check — must be defined BEFORE the catch-all SPA route
@app.get("/health")
def health_check():
    return {"status": "ok", "service": "Task Dashboard API"}

# Serve React Frontend (Single Service Mode)
frontend_dist = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../frontend/dist")

if os.path.exists(frontend_dist):
    assets_dir = os.path.join(frontend_dist, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    # Serve index.html for all non-API routes (SPA fallback)
    @app.get("/{full_path:path}")
    async def serve_react_app(full_path: str):
        if full_path.startswith("api"):
            from fastapi import HTTPException
            raise HTTPException(status_code=404, detail="API Endpoint not found")
        index_file = os.path.join(frontend_dist, "index.html")
        return FileResponse(index_file)
