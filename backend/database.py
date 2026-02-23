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

def get_db(tenant_id: str = Header(None, alias="X-Tenant-ID")):
    """
    Dependency to get a tenant-specific DB session.
    """
    if not tenant_id:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="X-Tenant-ID header is required")
    
    # ensure tenant_id is valid string/path safe
    tenant_id = os.path.basename(tenant_id)
    # print(f"DEBUG: Using Tenant DB: {tenant_id}")
    engine = get_tenant_engine(tenant_id)
    
    # We also need to ensure tables exist in the tenant DB
    import tenant_models 
    tenant_models.Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    
    try:
        yield db
    finally:
        db.close()
