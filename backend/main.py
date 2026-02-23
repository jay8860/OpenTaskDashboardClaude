from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from database import main_engine, get_main_db
from routers import tasks, auth, saas, employees, billing
import os
from dotenv import load_dotenv

# Load environment variables (once)
load_dotenv()

# Note: Main DB tables are initialized in routers/saas.py or via a dedicated script
# Tenant DB tables are initialized dynamically in get_db()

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
