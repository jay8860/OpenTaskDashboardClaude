import os
import threading
from sqlalchemy import create_engine, event
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from fastapi import Header

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
TENANTS_DIR = os.path.join(DATA_DIR, "tenants")

# Ensure directories exist
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(TENANTS_DIR, exist_ok=True)


def _set_sqlite_pragmas(engine):
    """WAL mode lets readers and a writer proceed concurrently instead of
    blocking; busy_timeout makes a connection that does need to wait retry
    for up to 15s instead of raising 'database is locked' immediately. Every
    request opens its own connection (main DB via the auth middleware, plus
    a tenant DB via get_db) — without this, a handful of concurrent requests
    from one page load (Promise.all-style) reliably ends in a locked-DB
    exception that escapes as a raw 500 with no CORS headers, since it
    happens outside the auth middleware's own try/except."""
    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.execute("PRAGMA busy_timeout=15000;")
        finally:
            cursor.close()
    return engine


# --- Main/Global Database (Auth & Organizations) ---
MAIN_DB_URL = f"sqlite:///{os.path.join(DATA_DIR, 'main.db')}"
main_engine = _set_sqlite_pragmas(create_engine(MAIN_DB_URL, connect_args={"check_same_thread": False}))
MainSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=main_engine)

# Global (main.db) models use Base; tenant models use their own TenantBase
# (tenant_models.py: `from database import TenantBase as Base`). These must
# NOT be the same declarative base: sharing one meant tenant_models.Base.
# metadata.create_all() — run against every tenant's own SQLite file — also
# tried to create global_users/organizations/memberships in there, since
# they were registered on the same shared MetaData. Under concurrent
# requests that each open a fresh engine (see get_tenant_engine below), two
# requests' create_all() calls raced on "already exists" for those tables.
Base = declarative_base()
TenantBase = declarative_base()

# --- Tenant Database Management ---
# Cache one engine per tenant (keyed by tenant_id) instead of constructing a
# fresh SQLAlchemy Engine on every request: besides being wasteful, a fresh
# engine's own create_all()/migration check has no memory of a sibling
# request's fresh engine also running the same check moments earlier,
# which is what actually made the schema-creation race above possible.
_tenant_engines: dict = {}
_initialized_tenant_engines: set = set()
_tenant_engines_lock = threading.Lock()


def get_tenant_engine(tenant_id: str):
    if tenant_id not in _tenant_engines:
        with _tenant_engines_lock:
            if tenant_id not in _tenant_engines:  # re-check inside the lock
                tenant_db_path = os.path.join(TENANTS_DIR, f"tenant_{tenant_id}.db")
                url = f"sqlite:///{tenant_db_path}"
                _tenant_engines[tenant_id] = _set_sqlite_pragmas(create_engine(url, connect_args={"check_same_thread": False}))
    return _tenant_engines[tenant_id]


def get_main_db():
    db = MainSessionLocal()
    try:
        yield db
    finally:
        db.close()

from fastapi import Header

# ... (rest of imports)

def _tenant_session_factory(tenant_id: str):
    tenant_id = os.path.basename(tenant_id)  # path-safe
    engine = get_tenant_engine(tenant_id)

    # Ensure tables exist in the tenant DB, and apply any additive migrations
    # (new columns on an existing tenant DB file) — only once per engine
    # (i.e. once per process per tenant), not on every request.
    if tenant_id not in _initialized_tenant_engines:
        with _tenant_engines_lock:
            if tenant_id not in _initialized_tenant_engines:  # re-check inside the lock
                import tenant_models
                tenant_models.Base.metadata.create_all(bind=engine)
                tenant_models.apply_non_destructive_migrations(engine)
                _initialized_tenant_engines.add(tenant_id)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db(tenant_id: str = Header(None, alias="X-Tenant-ID")):
    """
    Dependency to get a tenant-specific DB session, for use inside a request
    that already carries the X-Tenant-ID header. Authorization (does this
    caller actually belong to this tenant?) is enforced separately by the
    enforce_api_auth middleware in main.py — this function only picks which
    SQLite file to open.
    """
    if not tenant_id:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="X-Tenant-ID header is required")

    SessionLocal = _tenant_session_factory(tenant_id)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def open_tenant_session(tenant_id: str):
    """
    Non-dependency variant for code paths with no request headers to read
    from (e.g. the Telegram webhook, which gets tenant_id from the URL path
    and its own per-org secret instead of a logged-in user's header). Caller
    is responsible for closing the returned session.
    """
    SessionLocal = _tenant_session_factory(tenant_id)
    return SessionLocal()
