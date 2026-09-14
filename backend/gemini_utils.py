"""Per-tenant Gemini API key resolution.

Each org can set its own Gemini key under Settings -> Integrations (stored
encrypted on Organization.gemini_api_key_encrypted). If an org hasn't set
one yet, we fall back to a platform-wide GEMINI_API_KEY env var if the
operator configured one — but never to another org's key. This is the only
place document_ai.py's functions get an api_key from, so a request for one
tenant can never accidentally use another tenant's Gemini key.
"""
import os
from typing import Optional

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

import main_models
from crypto_utils import decrypt_secret
from database import get_main_db


def resolve_gemini_key(org: main_models.Organization) -> str:
    if org and org.gemini_api_key_encrypted:
        key = decrypt_secret(org.gemini_api_key_encrypted)
        if key:
            return key
    return os.getenv("GEMINI_API_KEY", "")


def get_current_org(
    tenant_id: Optional[str] = Header(None, alias="X-Tenant-ID"),
    main_db: Session = Depends(get_main_db),
) -> main_models.Organization:
    if not tenant_id:
        raise HTTPException(status_code=400, detail="X-Tenant-ID header is required")
    org = main_db.query(main_models.Organization).filter(
        main_models.Organization.tenant_id == os.path.basename(tenant_id)
    ).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    return org
