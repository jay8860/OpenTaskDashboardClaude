from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import or_
from database import get_main_db as get_db
import main_models as models
from pydantic import BaseModel
from passlib.context import CryptContext
from jose import jwt
from datetime import datetime, timedelta
import secrets
import os

from tenant_auth import get_current_user as _get_current_tenant_user

router = APIRouter(prefix="/auth", tags=["auth"])

# --- Security Config ---
SECRET_KEY = os.getenv("SECRET_KEY", "super-secret-key-change-me")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 # 1 day

pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")

# --- Schemas ---
class LoginRequest(BaseModel):
    username: str
    password: str

class ForgotPasswordRequest(BaseModel):
    email: str

class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str

class HintResponse(BaseModel):
    hint: str

# --- Helpers ---
def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

# --- Endpoints ---

@router.post("/login")
def login(request: LoginRequest, db: Session = Depends(get_db)):
    # Allow login by username OR email
    user = db.query(models.GlobalUser).filter(
        or_(
            models.GlobalUser.username == request.username,
            models.GlobalUser.email == request.username
        )
    ).first()
    
    if not user:
        raise HTTPException(status_code=400, detail="User not found")
    
    # Defensive password check
    is_valid = False
    hashed = user.hashed_password or ""
    
    # Check for pbkdf2-sha256 or bcrypt (legacy) prefixes
    if hashed.startswith("$pbkdf2-sha256$") or hashed.startswith("$2b$") or hashed.startswith("$2a$") or hashed.startswith("$"):
        try:
            if verify_password(request.password, hashed):
                is_valid = True
        except Exception:
            pass
            
    # Fallback for plain-text or if verify failed
    if not is_valid and request.password == hashed:
        is_valid = True
            
    if not is_valid:
        raise HTTPException(status_code=400, detail="Password mismatch")
    
    access_token = create_access_token(data={"sub": user.username})
    return {
        "access_token": access_token, 
        "token_type": "bearer",
        "user": {
            "username": user.username,
            "id": user.id,
            "role": "superadmin" if user.is_superuser else "user",
            "organizations": [{"name": m.organization.name, "tenant_id": m.organization.tenant_id, "role": m.role} for m in user.memberships]
        }
    }

# --- Debug Endpoints ---
@router.get("/debug/users")
def debug_users(db: Session = Depends(get_db)):
    users = db.query(models.GlobalUser).all()
    return [{"username": u.username, "email": u.email} for u in users]

# Hint system removed for global SaaS as it's less secure.


@router.get("/me")
def get_me(current_user=Depends(_get_current_tenant_user)):
    """Returns the caller's role and module_access within the org named by
    X-Tenant-ID. Kept separate from /login (which returns every org the user
    belongs to but not per-org module_access) so the frontend can re-check
    this whenever the active org changes without a fresh login."""
    return {
        "username": current_user.username,
        "role": current_user.role,
        "is_superuser": current_user.is_superuser,
        "module_access": current_user.module_access,
    }

@router.post("/forgot-password")
def forgot_password(request: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(models.GlobalUser).filter(models.GlobalUser.email == request.email).first()
    if not user:
        # Don't reveal user existence
        return {"message": "If this email is registered, a reset link has been sent."}
    
    # Generate Token
    token = secrets.token_urlsafe(32)
    user.reset_token = token
    user.reset_token_expiry = datetime.utcnow() + timedelta(hours=1)
    db.commit()

    # "Send" Email (Log to Console)
    reset_link = f"https://{os.getenv('RAILWAY_STATIC_URL', 'localhost:5173')}/reset-password?token={token}"
    print(f"\n[EMAIL MOCK] To: {request.email}\nSubject: Password Reset\nBody: Click here to reset: {reset_link}\n")

    return {"message": "If this email is registered, a reset link has been sent."}

@router.post("/reset-password")
def reset_password(request: ResetPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(models.GlobalUser).filter(models.GlobalUser.reset_token == request.token).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid token")
    
    if user.reset_token_expiry < datetime.utcnow():
        raise HTTPException(status_code=400, detail="Token expired")
    
    # Reset
    user.hashed_password = get_password_hash(request.new_password)
    user.reset_token = None
    user.reset_token_expiry = None
    db.commit()

    return {"message": "Password updated successfully"}
