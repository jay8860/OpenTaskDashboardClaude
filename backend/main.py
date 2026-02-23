from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from database import main_engine, get_main_db
from main_models import Base, GlobalUser
from routers import tasks, auth, saas, employees, billing
from passlib.context import CryptContext
from sqlalchemy.orm import Session
import os
from dotenv import load_dotenv

# Load environment variables (once)
load_dotenv()

# Ensure all main DB tables exist
Base.metadata.create_all(bind=main_engine)

def ensure_superadmin():
    """Create superadmin account on startup if it doesn't exist."""
    pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
    email = os.getenv("ADMIN_EMAIL", "admin@example.com")
    username = os.getenv("ADMIN_USERNAME", "superadmin")
    password = os.getenv("ADMIN_PASSWORD", "admin123")

    db: Session = next(get_main_db())
    try:
        existing = db.query(GlobalUser).filter(GlobalUser.username == username).first()
        if not existing:
            user = GlobalUser(
                username=username,
                email=email,
                hashed_password=pwd_context.hash(password),
                is_superuser=True,
                is_active=True
            )
            db.add(user)
            db.commit()
            print(f"✅ Superadmin created: {username} / {password}")
        else:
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

app.include_router(saas.router, prefix="/api/saas", tags=["saas"])
app.include_router(tasks.router, prefix="/api/tasks", tags=["tasks"])
app.include_router(auth.router, prefix="/api")
app.include_router(employees.router, prefix="/api/employees", tags=["employees"])
app.include_router(billing.router, prefix="/api", tags=["billing"])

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
