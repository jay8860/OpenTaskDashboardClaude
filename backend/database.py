import os
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from fastapi import Header

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
TENANTS_DIR = os.path.join(DATA_DIR, "tenants")

# Ensure directories exist
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(TENANTS_DIR, exist_ok=True)

# --- Main/Global Database (Auth & Organizations) ---
MAIN_DB_URL = f"sqlite:///{os.path.join(DATA_DIR, 'main.db')}"
main_engine = create_engine(MAIN_DB_URL, connect_args={"check_same_thread": False})
MainSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=main_engine)

Base = declarative_base()

# --- Tenant Database Management ---
def get_tenant_engine(tenant_id: str):
    tenant_db_path = os.path.join(TENANTS_DIR, f"tenant_{tenant_id}.db")
    url = f"sqlite:///{tenant_db_path}"
    return create_engine(url, connect_args={"check_same_thread": False})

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
    # (new columns on an existing tenant DB file) before handing out a session.
    import tenant_models
    tenant_models.Base.metadata.create_all(bind=engine)
    tenant_models.apply_non_destructive_migrations(engine)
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
