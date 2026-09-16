from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session
from database import get_main_db
import main_models
from pydantic import BaseModel, EmailStr
from typing import Optional
import uuid
from routers.auth import get_password_hash

router = APIRouter()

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
        hashed_password=get_password_hash(org.password)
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

@router.get("/organization/{tenant_id}/schema")
def get_org_schema(tenant_id: str, db: Session = Depends(get_main_db)):
    org = db.query(main_models.Organization).filter(main_models.Organization.tenant_id == tenant_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    return {"schema": org.form_schema or []}

@router.put("/organization/{tenant_id}/schema")
def update_org_schema(tenant_id: str, update: SchemaUpdate, db: Session = Depends(get_main_db)):
    org = db.query(main_models.Organization).filter(main_models.Organization.tenant_id == tenant_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    org.form_schema = update.form_schema
    db.commit()
    return {"message": "Schema updated", "schema": org.form_schema}

# --- Super Admin Management ---

@router.get("/admin/tenants")
def get_all_tenants(db: Session = Depends(get_main_db)):
    # In a real app, verify user is super admin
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
def create_tenant_by_admin(org: OrgCreate, db: Session = Depends(get_main_db)):
    # Reuse register logic
    return register_organization(org, db)

@router.delete("/admin/tenant/{tenant_id}")
def delete_tenant(tenant_id: str, db: Session = Depends(get_main_db)):
    # In a real app, verify user is super admin
    org = db.query(main_models.Organization).filter(main_models.Organization.tenant_id == tenant_id).first()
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

@router.get("/admin/tenant/{tenant_id}")
def get_tenant_details(tenant_id: str, db: Session = Depends(get_main_db)):
    org = db.query(main_models.Organization).filter(main_models.Organization.tenant_id == tenant_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    
    return {
        "name": org.name,
        "tenant_id": org.tenant_id,
        "schema": org.form_schema or []
    }
