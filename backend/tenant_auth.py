"""
Authentication + per-organization authorization.

Every tenant-scoped request must present:
  - Authorization: Bearer <JWT>   (who is calling)
  - X-Tenant-ID: <org tenant_id>  (which org's data they want)

This module resolves both together and confirms the calling user actually
has a Membership in that org before any tenant-scoped router runs. Without
this, X-Tenant-ID alone would let anyone who learns/guesses another org's
tenant_id read or write that org's data (there was previously no check at
all — see main.py's enforce_api_auth middleware, which calls into this
module for every /api/* request).

`CurrentUser` also stands in for the old single-tenant ReviewDashboard's
`models.User` type across the ported routers (departments/tasks/reviews/etc
import `models.User` purely as a Depends() return-type annotation) — see the
`User = CurrentUser` alias at the bottom of tenant_models.py.
"""
import json
import os
from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, Header, HTTPException
from jose import JWTError, jwt
from sqlalchemy.orm import Session

import main_models
from database import get_main_db

SECRET_KEY = os.getenv("SECRET_KEY", "super-secret-key-change-me")
ALGORITHM = "HS256"

AVAILABLE_MODULES = [
    "overview",
    "tasks",
    "analytics",
    "employees",
    "departments",
    "reviews",
    "todos",
    "planner",
    "field_visits",
    "general_info",
    "integrations",
]


def normalize_module_access(raw_modules, role: Optional[str]) -> list:
    if role == "admin":
        return AVAILABLE_MODULES.copy()
    if not raw_modules:
        return []
    modules = []
    for item in raw_modules:
        key = str(item).strip().lower().replace("-", "_").replace(" ", "_")
        if key in AVAILABLE_MODULES and key not in modules:
            modules.append(key)
    return modules


def parse_module_access(raw_value: Optional[str], role: Optional[str]) -> list:
    if role == "admin":
        return AVAILABLE_MODULES.copy()
    if not raw_value:
        return ["tasks", "employees"]
    try:
        parsed = json.loads(raw_value)
    except Exception:
        parsed = [x.strip() for x in str(raw_value).split(",")]
    if not isinstance(parsed, list):
        parsed = []
    normalized = normalize_module_access(parsed, role)
    return normalized or ["tasks", "employees"]


@dataclass
class CurrentUser:
    """Lightweight stand-in for a DB row — never persisted itself."""
    id: int
    username: str
    email: Optional[str]
    is_superuser: bool
    tenant_id: Optional[str]
    organization_id: Optional[int]
    role: str  # "admin" | "manager" | "viewer" (role within the current org, or "admin" for superuser)
    module_access: list


def _decode_token(authorization: Optional[str]) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Unauthorized")
    token = authorization.split(" ", 1)[1].strip()
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


def resolve_current_user(
    authorization: Optional[str],
    tenant_id: Optional[str],
    main_db: Session,
    require_tenant: bool = True,
) -> CurrentUser:
    payload = _decode_token(authorization)
    username = payload.get("sub")
    if not username:
        raise HTTPException(status_code=401, detail="Invalid token payload")

    user = main_db.query(main_models.GlobalUser).filter(
        main_models.GlobalUser.username == username
    ).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")

    if user.is_superuser and not tenant_id:
        # Superadmin acting platform-wide (e.g. /api/saas/admin/*), no org context.
        return CurrentUser(
            id=user.id, username=user.username, email=user.email, is_superuser=True,
            tenant_id=None, organization_id=None, role="admin", module_access=AVAILABLE_MODULES.copy(),
        )

    if not tenant_id:
        if require_tenant:
            raise HTTPException(status_code=400, detail="X-Tenant-ID header is required")
        return CurrentUser(
            id=user.id, username=user.username, email=user.email, is_superuser=user.is_superuser,
            tenant_id=None, organization_id=None, role="viewer", module_access=[],
        )

    tenant_id = os.path.basename(tenant_id)  # defense-in-depth, matches database.get_db
    org = main_db.query(main_models.Organization).filter(
        main_models.Organization.tenant_id == tenant_id
    ).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    if user.is_superuser:
        role = "admin"
        module_access = AVAILABLE_MODULES.copy()
    else:
        membership = main_db.query(main_models.Membership).filter(
            main_models.Membership.user_id == user.id,
            main_models.Membership.organization_id == org.id,
        ).first()
        if not membership:
            raise HTTPException(status_code=403, detail="You do not have access to this organization")
        role = membership.role
        module_access = parse_module_access(membership.module_access, role)

    return CurrentUser(
        id=user.id, username=user.username, email=user.email, is_superuser=user.is_superuser,
        tenant_id=org.tenant_id, organization_id=org.id, role=role, module_access=module_access,
    )


def get_current_user(
    authorization: Optional[str] = Header(None),
    tenant_id: Optional[str] = Header(None, alias="X-Tenant-ID"),
    main_db: Session = Depends(get_main_db),
) -> CurrentUser:
    return resolve_current_user(authorization, tenant_id, main_db, require_tenant=True)


def get_current_user_optional(
    authorization: Optional[str] = Header(None),
    tenant_id: Optional[str] = Header(None, alias="X-Tenant-ID"),
    main_db: Session = Depends(get_main_db),
) -> Optional[CurrentUser]:
    try:
        return resolve_current_user(authorization, tenant_id, main_db, require_tenant=True)
    except HTTPException:
        return None


def require_admin(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user
