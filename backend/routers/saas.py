from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session
from database import get_main_db
import main_models
from pydantic import BaseModel, EmailStr
from typing import List, Optional
import json
import uuid
from routers.auth import get_password_hash
from crypto_utils import encrypt_credential, decrypt_credential
from tenant_auth import CurrentUser, get_current_user, normalize_module_access, parse_module_access, AVAILABLE_MODULES

router = APIRouter()

MEMBER_ROLES = {"admin", "manager", "viewer"}


def _require_org_match(current_user: CurrentUser, org_tenant_id: str):
    """Every /organization/{org_tenant_id}/... endpoint below is admin-gated
    by main.py's ADMIN_ONLY_PREFIXES check, but that check only confirms the
    caller is an admin of *some* org (whichever X-Tenant-ID they sent) — it
    never confirmed the path's org_tenant_id is that same org. Without this,
    an admin of Org A could pass their own X-Tenant-ID (satisfying the admin
    check) while naming Org B in the URL and read/overwrite Org B's schema
    or members. Superusers legitimately act across orgs, so only non-supers
    are pinned to their own tenant_id.

    The path parameter is named org_tenant_id (not tenant_id) specifically
    because get_current_user's own Header parameter is named tenant_id —
    FastAPI matches dependency parameter names against the route's path
    template across the WHOLE dependency tree, so a path param and a
    same-named Header param on any route with get_current_user in its
    dependencies raises "Cannot use Header for path param" at import time."""
    if current_user.is_superuser:
        return
    if current_user.tenant_id != org_tenant_id:
        raise HTTPException(status_code=403, detail="Not a member of this organization")


def _require_superuser(current_user: CurrentUser):
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Superadmin access required")

# Main tables are created once at startup in main.py (Base.metadata.create_all).
# A second create_all() here raced with it under WAL mode/concurrent requests
# ("table X already exists") once real concurrent traffic started hitting
# both at once — checkfirst's reflect-then-create isn't atomic across two
# separate call sites, so keep exactly one place that creates these tables.

class OrgCreate(BaseModel):
    name: str
    username: str
    email: EmailStr
    password: str

@router.post("/register")
def register_organization(org: OrgCreate, db: Session = Depends(get_main_db)):
    # 1. Check if user or org already exists
    existing_email = db.query(main_models.GlobalUser).filter(main_models.GlobalUser.email == org.email).first()
    if existing_email:
        raise HTTPException(status_code=400, detail="User with this email already exists")
    
    existing_username = db.query(main_models.GlobalUser).filter(main_models.GlobalUser.username == org.username).first()
    if existing_username:
        raise HTTPException(status_code=400, detail="User with this username already exists")
    
    # 2. Create Global User
    # In a real app, hash the password
    new_user = main_models.GlobalUser(
        username=org.username,
        email=org.email,
        hashed_password=get_password_hash(org.password),
        password_encrypted=encrypt_credential(org.password),
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    # 3. Create Organization
    tenant_id = str(uuid.uuid4())[:8] # Short unique ID for DB name
    
    # Default Form Schema
    default_schema = [
        {"id": "c1", "label": "Serial Number", "type": "text", "key": "serial_no"},
        {"id": "c2", "label": "Date of Entry", "type": "date", "key": "entry_date"},
        {"id": "c3", "label": "Name of Applicant", "type": "text", "key": "applicant_name"},
        {"id": "c4", "label": "Father's/Husband's Name", "type": "text", "key": "father_name"},
        {"id": "c5", "label": "Mobile Number", "type": "text", "key": "mobile_no"},
        {"id": "c6", "label": "Village Name", "type": "text", "key": "village"},
        {"id": "c7", "label": "Gram Panchayat", "type": "text", "key": "gram_panchayat"},
        {"id": "c8", "label": "Block Name", "type": "text", "key": "block"},
        {"id": "c9", "label": "Description of Issue/Scheme", "type": "textarea", "key": "issue_description"},
        {"id": "c10", "label": "Nature of Entry", "type": "select", "key": "nature", "options": ["Complaint", "Demand", "Application"]},
        {"id": "c11", "label": "Department Concerned", "type": "text", "key": "department"},
        {"id": "c12", "label": "Reference/Application ID", "type": "text", "key": "ref_id"},
        {"id": "c13", "label": "Department Comments", "type": "textarea", "key": "dept_comments"}
    ]

    new_org = main_models.Organization(
        name=org.name,
        tenant_id=tenant_id,
        owner_id=new_user.id,
        form_schema=default_schema
    )
    db.add(new_org)
    db.commit()
    db.refresh(new_org)

    # 4. Create initial Admin Membership
    new_membership = main_models.Membership(
        user_id=new_user.id,
        organization_id=new_org.id,
        role="admin"
    )
    db.add(new_membership)
    db.commit()
    
    return {
        "message": "Organization created successfully",
        "organization": new_org.name,
        "tenant_id": new_org.tenant_id,
        "username": new_user.username
    }

@router.get("/me")
def get_current_user_profile(user_id: int, db: Session = Depends(get_main_db)):
    user = db.query(main_models.GlobalUser).filter(main_models.GlobalUser.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return {
        "username": user.username,
        "email": user.email,
        "organizations": [{"name": o.name, "tenant_id": o.tenant_id} for o in user.organizations]
    }

# --- Schema Management ---
class SchemaUpdate(BaseModel):
    form_schema: list  # renamed from 'schema' to avoid shadowing Pydantic's BaseModel.schema

@router.get("/organization/{org_tenant_id}/schema")
def get_org_schema(org_tenant_id: str, db: Session = Depends(get_main_db), current_user: CurrentUser = Depends(get_current_user)):
    _require_org_match(current_user, org_tenant_id)
    org = db.query(main_models.Organization).filter(main_models.Organization.tenant_id == org_tenant_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    return {"schema": org.form_schema or []}

@router.put("/organization/{org_tenant_id}/schema")
def update_org_schema(org_tenant_id: str, update: SchemaUpdate, db: Session = Depends(get_main_db), current_user: CurrentUser = Depends(get_current_user)):
    _require_org_match(current_user, org_tenant_id)
    org = db.query(main_models.Organization).filter(main_models.Organization.tenant_id == org_tenant_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    org.form_schema = update.form_schema
    db.commit()
    return {"message": "Schema updated", "schema": org.form_schema}


# --- Organization Members (per-org staff, distinct from the superadmin's
# platform-wide /admin/tenants list below) ---

class MemberCreate(BaseModel):
    username: str
    email: EmailStr
    password: Optional[str] = None
    role: str = "viewer"
    module_access: Optional[List[str]] = None


class MemberUpdate(BaseModel):
    role: Optional[str] = None
    module_access: Optional[List[str]] = None


def _member_to_dict(membership: main_models.Membership) -> dict:
    user = membership.user
    return {
        "membership_id": membership.id,
        "user_id": user.id,
        "username": user.username,
        "email": user.email,
        "role": membership.role,
        "module_access": parse_module_access(membership.module_access, membership.role),
        "created_at": str(membership.created_at) if membership.created_at else None,
    }


@router.get("/organization/{org_tenant_id}/members")
def list_org_members(org_tenant_id: str, db: Session = Depends(get_main_db), current_user: CurrentUser = Depends(get_current_user)):
    _require_org_match(current_user, org_tenant_id)
    org = db.query(main_models.Organization).filter(main_models.Organization.tenant_id == org_tenant_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    memberships = db.query(main_models.Membership).filter(main_models.Membership.organization_id == org.id).all()
    return [_member_to_dict(m) for m in memberships]


@router.post("/organization/{org_tenant_id}/members")
def add_org_member(org_tenant_id: str, request: MemberCreate, db: Session = Depends(get_main_db), current_user: CurrentUser = Depends(get_current_user)):
    _require_org_match(current_user, org_tenant_id)
    org = db.query(main_models.Organization).filter(main_models.Organization.tenant_id == org_tenant_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    role = (request.role or "viewer").strip().lower()
    if role not in MEMBER_ROLES:
        raise HTTPException(status_code=400, detail=f"Role must be one of {sorted(MEMBER_ROLES)}")

    # Global identities are shared across orgs — attach the existing user by
    # username/email if one exists, rather than erroring, so an already-
    # registered person can be added to a second org without a new account.
    user = db.query(main_models.GlobalUser).filter(
        (main_models.GlobalUser.username == request.username) | (main_models.GlobalUser.email == request.email)
    ).first()
    if not user:
        if not request.password or len(request.password) < 6:
            raise HTTPException(status_code=400, detail="Password (min 6 characters) is required for a new user")
        user = main_models.GlobalUser(
            username=request.username,
            email=request.email,
            hashed_password=get_password_hash(request.password),
            password_encrypted=encrypt_credential(request.password),
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    existing = db.query(main_models.Membership).filter(
        main_models.Membership.user_id == user.id,
        main_models.Membership.organization_id == org.id,
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="This user is already a member of this organization")

    modules = normalize_module_access(request.module_access or [], role)
    membership = main_models.Membership(
        user_id=user.id,
        organization_id=org.id,
        role=role,
        module_access=json.dumps(modules),
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return _member_to_dict(membership)


@router.put("/organization/{org_tenant_id}/members/{user_id}")
def update_org_member(org_tenant_id: str, user_id: int, request: MemberUpdate, db: Session = Depends(get_main_db), current_user: CurrentUser = Depends(get_current_user)):
    _require_org_match(current_user, org_tenant_id)
    org = db.query(main_models.Organization).filter(main_models.Organization.tenant_id == org_tenant_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    membership = db.query(main_models.Membership).filter(
        main_models.Membership.user_id == user_id,
        main_models.Membership.organization_id == org.id,
    ).first()
    if not membership:
        raise HTTPException(status_code=404, detail="Member not found")

    new_role = membership.role
    if request.role is not None:
        new_role = request.role.strip().lower()
        if new_role not in MEMBER_ROLES:
            raise HTTPException(status_code=400, detail=f"Role must be one of {sorted(MEMBER_ROLES)}")
        if user_id == current_user.id and new_role != "admin":
            raise HTTPException(status_code=400, detail="You cannot demote your own admin role")
        membership.role = new_role

    if request.module_access is not None or request.role is not None:
        raw = request.module_access if request.module_access is not None else parse_module_access(membership.module_access, new_role)
        membership.module_access = json.dumps(normalize_module_access(raw, new_role))

    db.commit()
    db.refresh(membership)
    return _member_to_dict(membership)


@router.delete("/organization/{org_tenant_id}/members/{user_id}")
def remove_org_member(org_tenant_id: str, user_id: int, db: Session = Depends(get_main_db), current_user: CurrentUser = Depends(get_current_user)):
    _require_org_match(current_user, org_tenant_id)
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot remove your own membership")
    org = db.query(main_models.Organization).filter(main_models.Organization.tenant_id == org_tenant_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    membership = db.query(main_models.Membership).filter(
        main_models.Membership.user_id == user_id,
        main_models.Membership.organization_id == org.id,
    ).first()
    if not membership:
        raise HTTPException(status_code=404, detail="Member not found")

    db.delete(membership)
    db.commit()
    return {"message": "Member removed"}

# --- Super Admin Management ---
# These act platform-wide across every organization, so every endpoint here
# must confirm current_user.is_superuser itself: main.py's ADMIN_ONLY_PREFIXES
# does not cover "/api/saas/admin" (it's listed in NO_TENANT_REQUIRED_PREFIXES
# instead, purely so the request doesn't need an X-Tenant-ID header at all) —
# without the explicit check below, ANY authenticated user, including a
# viewer-role member of one small org, could list every organization on the
# platform or delete an arbitrary tenant by guessing/enumerating its id.

@router.get("/admin/tenants")
def get_all_tenants(db: Session = Depends(get_main_db), current_user: CurrentUser = Depends(get_current_user)):
    _require_superuser(current_user)
    orgs = db.query(main_models.Organization).all()
    return [{
        "id": o.id,
        "name": o.name,
        "tenant_id": o.tenant_id,
        "created_at": o.created_at,
        "owner_email": o.owner.email if o.owner else "N/A",
        "username": o.owner.username if o.owner else "N/A"
    } for o in orgs]

@router.post("/admin/tenants")
def create_tenant_by_admin(org: OrgCreate, db: Session = Depends(get_main_db), current_user: CurrentUser = Depends(get_current_user)):
    _require_superuser(current_user)
    # Reuse register logic
    return register_organization(org, db)

@router.delete("/admin/tenant/{target_tenant_id}")
def delete_tenant(target_tenant_id: str, db: Session = Depends(get_main_db), current_user: CurrentUser = Depends(get_current_user)):
    _require_superuser(current_user)
    org = db.query(main_models.Organization).filter(main_models.Organization.tenant_id == target_tenant_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Optional: Delete associated user if they only have this org?
    # For now, just delete the org and its memberships.

    # Delete Memberships
    db.query(main_models.Membership).filter(main_models.Membership.organization_id == org.id).delete()

    # Delete Org
    db.delete(org)
    db.commit()

    return {"message": "Organization deleted successfully"}

@router.get("/admin/tenant/{target_tenant_id}")
def get_tenant_details(target_tenant_id: str, db: Session = Depends(get_main_db), current_user: CurrentUser = Depends(get_current_user)):
    _require_superuser(current_user)
    org = db.query(main_models.Organization).filter(main_models.Organization.tenant_id == target_tenant_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    return {
        "name": org.name,
        "tenant_id": org.tenant_id,
        "schema": org.form_schema or []
    }


# --- Master-admin credential vault ---
class AdminPasswordSet(BaseModel):
    user_id: int
    new_password: str


@router.get("/admin/credentials")
def list_admin_credentials(db: Session = Depends(get_main_db), current_user: CurrentUser = Depends(get_current_user)):
    """Every org's admin logins + passwords. Master admin (superuser) only.
    password is null for accounts whose password predates the vault; set a
    new one via PUT /admin/credentials to populate it."""
    _require_superuser(current_user)
    out = []
    for org in db.query(main_models.Organization).all():
        admins = [m.user for m in org.memberships if m.role == "admin" and m.user]
        if org.owner and org.owner not in admins:
            admins.insert(0, org.owner)
        out.append({
            "organization": org.name,
            "tenant_id": org.tenant_id,
            "admins": [{
                "user_id": u.id,
                "username": u.username,
                "email": u.email,
                "is_owner": bool(org.owner and u.id == org.owner.id),
                "password": decrypt_credential(u.password_encrypted),
            } for u in admins],
        })
    return out


@router.put("/admin/credentials")
def set_admin_password(req: AdminPasswordSet, db: Session = Depends(get_main_db), current_user: CurrentUser = Depends(get_current_user)):
    _require_superuser(current_user)
    if len(req.new_password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")
    user = db.query(main_models.GlobalUser).filter(main_models.GlobalUser.id == req.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.hashed_password = get_password_hash(req.new_password)
    user.password_encrypted = encrypt_credential(req.new_password)
    db.commit()
    return {"message": "Password updated"}
