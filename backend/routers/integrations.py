"""
Per-org integration settings: each organization brings its own Telegram bot
token and Gemini API key instead of sharing the platform operator's. Only an
org admin can view/change these. Secrets are Fernet-encrypted at rest
(crypto_utils) and never returned in plaintext — GET responses only say
whether a key is configured plus a masked tail, never the value itself.
"""
import os
from typing import Optional

import requests
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

import main_models
from crypto_utils import encrypt_secret, decrypt_secret, mask_secret
from database import get_main_db
from tenant_auth import get_current_user, CurrentUser

router = APIRouter()


def _get_org_for_admin(current_user: CurrentUser, main_db: Session) -> main_models.Organization:
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only an organization admin can manage integrations")
    org = main_db.query(main_models.Organization).filter(
        main_models.Organization.tenant_id == current_user.tenant_id
    ).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    return org


def _webhook_url(org: main_models.Organization) -> str:
    base = os.getenv("PUBLIC_BASE_URL") or os.getenv("RAILWAY_PUBLIC_DOMAIN")
    if base and not base.startswith("http"):
        base = f"https://{base}"
    base = (base or "http://localhost:8000").rstrip("/")
    return f"{base}/api/telegram/webhook/{org.tenant_id}/{org.telegram_webhook_secret}"


class IntegrationsUpdate(BaseModel):
    gemini_api_key: Optional[str] = None       # empty string clears it
    telegram_bot_token: Optional[str] = None   # empty string clears it


@router.get("/organization/integrations")
def get_integrations(
    current_user: CurrentUser = Depends(get_current_user),
    main_db: Session = Depends(get_main_db),
):
    org = _get_org_for_admin(current_user, main_db)
    gemini_plain = decrypt_secret(org.gemini_api_key_encrypted) if org.gemini_api_key_encrypted else ""
    telegram_plain = decrypt_secret(org.telegram_bot_token_encrypted) if org.telegram_bot_token_encrypted else ""
    return {
        "gemini_configured": bool(gemini_plain),
        "gemini_key_masked": mask_secret(gemini_plain) if gemini_plain else None,
        "gemini_platform_default_available": bool(os.getenv("GEMINI_API_KEY")),
        "telegram_configured": bool(telegram_plain),
        "telegram_bot_username": org.telegram_bot_username,
        "telegram_webhook_url": _webhook_url(org) if telegram_plain else None,
    }


@router.put("/organization/integrations")
def update_integrations(
    data: IntegrationsUpdate,
    current_user: CurrentUser = Depends(get_current_user),
    main_db: Session = Depends(get_main_db),
):
    org = _get_org_for_admin(current_user, main_db)

    if data.gemini_api_key is not None:
        org.gemini_api_key_encrypted = encrypt_secret(data.gemini_api_key.strip()) if data.gemini_api_key.strip() else None

    telegram_result = None
    if data.telegram_bot_token is not None:
        token = data.telegram_bot_token.strip()
        if not token:
            org.telegram_bot_token_encrypted = None
            org.telegram_bot_username = None
        else:
            try:
                resp = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=10)
                payload = resp.json()
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"Could not reach Telegram with this token: {exc}")
            if not payload.get("ok"):
                raise HTTPException(status_code=400, detail="Telegram rejected this bot token. Double-check it was copied in full from BotFather.")

            org.telegram_bot_token_encrypted = encrypt_secret(token)
            org.telegram_bot_username = payload["result"].get("username")

            webhook_url = _webhook_url(org)
            try:
                hook_resp = requests.get(
                    f"https://api.telegram.org/bot{token}/setWebhook",
                    params={"url": webhook_url, "drop_pending_updates": "true"},
                    timeout=10,
                )
                telegram_result = hook_resp.json()
            except Exception as exc:
                telegram_result = {"ok": False, "description": str(exc)}

    main_db.commit()
    main_db.refresh(org)

    response = {"message": "Integrations updated"}
    if telegram_result is not None:
        response["telegram_webhook_registration"] = telegram_result
        response["telegram_webhook_url"] = _webhook_url(org)
    return response


@router.post("/organization/integrations/verify-gemini")
def verify_gemini(
    current_user: CurrentUser = Depends(get_current_user),
    main_db: Session = Depends(get_main_db),
):
    org = _get_org_for_admin(current_user, main_db)
    from gemini_utils import resolve_gemini_key
    api_key = resolve_gemini_key(org)
    if not api_key:
        raise HTTPException(status_code=400, detail="No Gemini key configured for this org or the platform.")
    try:
        resp = requests.get(
            "https://generativelanguage.googleapis.com/v1beta/models",
            params={"key": api_key},
            timeout=15,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not reach Gemini: {exc}")
    if resp.status_code != 200:
        raise HTTPException(status_code=400, detail=f"Gemini rejected this key ({resp.status_code}). Check it was copied in full from aistudio.google.com.")
    return {"ok": True, "message": "Gemini key is valid."}
