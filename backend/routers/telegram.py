"""
Per-tenant Telegram bot, as a webhook instead of TaskAdderBot's original
long-polling process — one FastAPI endpoint serves every org, each at its
own URL (/api/telegram/webhook/{tenant_id}/{secret}), registered with
Telegram automatically when the org saves its bot token under Settings ->
Integrations (see routers/integrations.py:update_integrations). This
endpoint is intentionally NOT behind the JWT/X-Tenant-ID auth used by every
other route (main.py's enforce_api_auth skips /api/telegram/webhook/*) —
Telegram can't send a bearer token, so the random per-org `secret` path
segment is what stands in for authentication here. tenant_id alone is not
treated as secret (see get_current_org), but tenant_id+secret together must
match an org's stored telegram_webhook_secret before anything runs.

Ported from TaskAdderBot with the biggest architecture change being: no more
self-HTTP calls to a dashboard API (this *is* the dashboard now) and no more
google.generativeai SDK global state (see telegram_logic.gemini_generate_text
for why that matters once multiple tenants share one process).

Not yet ported from TaskAdderBot (see repo README): voice messages, the
"new event"/"delete event" free-text planner commands, Google Drive upload
for non-image attachments.
"""
import base64
import io
import json
import os
import re
import uuid
from datetime import date, datetime
from typing import Optional

import requests
from fastapi import APIRouter, Depends, HTTPException, Request
from PIL import Image
from sqlalchemy.orm import Session

import main_models
import tenant_models
from crypto_utils import decrypt_secret
from database import get_main_db, open_tenant_session, DATA_DIR
from gemini_utils import resolve_gemini_key
from telegram_logic import (
    deterministic_reply_intent,
    expand_assignee_text,
    extract_task_identifiers_from_message,
    gemini_generate_text,
    get_officer_prompt_list,
    infer_employee_by_topic,
    normalize_text_spaces,
    resolve_employee_assignment,
    strip_json_fences,
)

router = APIRouter()

UPLOADS_ROOT = os.path.join(DATA_DIR, "tenant_uploads")


def _send_telegram_message(bot_token: str, chat_id, text: str) -> None:
    try:
        requests.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            json={"chat_id": chat_id, "text": text[:4000], "parse_mode": "Markdown"},
            timeout=15,
        )
    except Exception:
        pass  # best-effort; the webhook still ACKs Telegram either way


def _download_telegram_file(bot_token: str, file_id: str) -> Optional[bytes]:
    try:
        info = requests.get(f"https://api.telegram.org/bot{bot_token}/getFile", params={"file_id": file_id}, timeout=15).json()
        file_path = info.get("result", {}).get("file_path")
        if not file_path:
            return None
        raw = requests.get(f"https://api.telegram.org/file/bot{bot_token}/{file_path}", timeout=30)
        return raw.content
    except Exception:
        return None


def _save_task_image(tenant_id: str, task_id: int, raw_bytes: bytes) -> Optional[str]:
    try:
        out_dir = os.path.join(UPLOADS_ROOT, tenant_id, "tasks")
        os.makedirs(out_dir, exist_ok=True)
        stored_name = f"task_{task_id}_{uuid.uuid4().hex}.png"
        with Image.open(io.BytesIO(raw_bytes)) as im:
            im = im.convert("RGB")
            im.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
            im.save(os.path.join(out_dir, stored_name), format="PNG", optimize=True)
        return f"/uploads/{tenant_id}/tasks/{stored_name}"
    except Exception:
        return None


def _generate_task_number(db: Session, assigned_agency: Optional[str]) -> str:
    prefix = "TSK"
    if assigned_agency:
        letters = re.sub(r"[^A-Za-z]", "", assigned_agency)
        if len(letters) >= 3:
            prefix = letters[:3].upper()
        elif letters:
            prefix = letters.upper().ljust(3, "X")
    existing = db.query(tenant_models.Task.task_number).filter(tenant_models.Task.task_number.like(f"{prefix}-%")).all()
    used = set()
    for (tn,) in existing:
        m = re.match(rf"^{re.escape(prefix)}-(\d+)$", tn or "")
        if m:
            used.add(int(m.group(1)))
    seq = 1
    while seq in used and seq <= 999:
        seq += 1
    return f"{prefix}-{str(seq).zfill(3)}"


def _resolve_assignees(officers, names: list):
    """names: list of free-text assignee strings (already split on connectors).
    Returns (primary_display, primary_id, [secondary_ids...], [extra_display_names])."""
    if not names:
        return "Steno", None, [], []
    expanded: list = []
    for n in names:
        expanded.extend(expand_assignee_text(officers, n))
    primary_display, primary_id = resolve_employee_assignment(officers, expanded[0])
    if not primary_id:
        inferred_disp, inferred_id = infer_employee_by_topic(officers, expanded[0])
        if inferred_id:
            primary_display, primary_id = inferred_disp or primary_display, inferred_id
    secondary_ids = []
    extra_names = []
    for extra in expanded[1:]:
        disp, emp_id = resolve_employee_assignment(officers, extra)
        if emp_id and emp_id not in secondary_ids and emp_id != primary_id:
            secondary_ids.append(emp_id)
            extra_names.append(disp or extra)
    return primary_display, primary_id, secondary_ids, extra_names


def _create_tasks_from_gemini(
    db: Session, api_key: str, prompt_input: str,
    image_b64: Optional[str] = None, image_mime: Optional[str] = None,
) -> str:
    officers = db.query(tenant_models.Employee).filter(tenant_models.Employee.is_active == True).all()
    officer_list = get_officer_prompt_list(officers)
    today_str = date.today().strftime("%Y-%m-%d")

    intent_prompt = (
        f"You are a smart Task Assistant. Today is {today_str}.\n\n"
        f"VALID OFFICERS LIST:\n{json.dumps(officer_list)}\n\n"
        "Extract one or more tasks from the input into a JSON object:\n"
        "{\n"
        '  \"data\": [\n'
        "    {\n"
        '      \"description\": \"Full sentence describing the task (never a generic label)\",\n'
        '      \"assigned_agencies\": [\"Official Display Name\", ...],\n'
        '      \"deadline_date\": \"YYYY-MM-DD or null\",\n'
        '      \"priority\": \"High\" or \"Normal\"\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "Rules:\n"
        "- If input is Hindi, translate to professional English but preserve proper nouns.\n"
        "- assigned_agencies: Official Display Name(s) from the list, in the order mentioned; "
        "use [\"Steno\"] if unclear.\n"
        "- priority is \"High\" only if the user says Urgent/High Priority, otherwise \"Normal\".\n"
        "- Combine asks about the same subject/location going to the same person into ONE task.\n"
        "Return ONLY the JSON object, no commentary."
    )

    parts = [{"text": f'Analyze this command: "{prompt_input}"\n\n{intent_prompt}' if not image_b64 else intent_prompt}]
    if image_b64:
        parts.append({"inlineData": {"mimeType": image_mime or "image/jpeg", "data": image_b64}})

    raw = gemini_generate_text(api_key, parts)
    parsed = json.loads(strip_json_fences(raw))
    task_list = parsed.get("data") if isinstance(parsed, dict) else parsed
    if not isinstance(task_list, list) or not task_list:
        return "⚠️ I couldn't find a task in that message."

    created_lines = []
    for item in task_list:
        if not isinstance(item, dict):
            continue
        description = normalize_text_spaces(item.get("description") or "")
        if not description:
            continue
        primary_display, primary_id, secondary_ids, extra_names = _resolve_assignees(
            officers, item.get("assigned_agencies") or []
        )
        deadline = None
        raw_deadline = (item.get("deadline_date") or "").strip() if item.get("deadline_date") else None
        if raw_deadline:
            try:
                deadline = date.fromisoformat(raw_deadline)
            except Exception:
                deadline = None

        task = tenant_models.Task(
            task_number=_generate_task_number(db, primary_display),
            description=description,
            assigned_agency=primary_display,
            assigned_employee_id=primary_id,
            allocated_date=date.today(),
            deadline_date=deadline,
            priority="High" if str(item.get("priority", "")).strip().lower() == "high" else "Normal",
            status="Pending",
            source="telegram",
        )
        db.add(task)
        db.flush()

        assignee_ids = ([primary_id] if primary_id else []) + secondary_ids
        for pos, emp_id in enumerate(assignee_ids):
            db.add(tenant_models.TaskAssignee(task_id=task.id, employee_id=emp_id, position=pos))
        if secondary_ids:
            task.secondary_assigned_employee_id = secondary_ids[0]

        assigned_display = primary_display or "Unassigned"
        if extra_names:
            assigned_display += ", " + ", ".join(extra_names)
        created_lines.append(
            f"✅ *{task.task_number}*: {description}\n👤 {assigned_display}"
            + (f"\n📅 {deadline}" if deadline else "")
        )

    db.commit()
    if not created_lines:
        return "⚠️ I couldn't find a task in that message."
    return "\n\n".join(created_lines)


def _handle_check(db: Session, query_text: str) -> str:
    officers = db.query(tenant_models.Employee).filter(tenant_models.Employee.is_active == True).all()
    _, emp_id = resolve_employee_assignment(officers, query_text)
    q = db.query(tenant_models.Task).filter(tenant_models.Task.status.in_(["Pending", "Overdue"]))
    if emp_id:
        q = q.filter(tenant_models.Task.assigned_employee_id == emp_id)
    else:
        q = q.filter(tenant_models.Task.assigned_agency.ilike(f"%{query_text}%"))
    rows = q.order_by(tenant_models.Task.deadline_date.asc()).limit(12).all()
    if not rows:
        return f"✅ No pending tasks found for {query_text}."
    lines = [f"Pending tasks for {query_text}:"]
    for t in rows:
        lines.append(f"- {t.task_number}: {(t.description or '')[:200]}")
    return "\n".join(lines)


def _handle_complete(db: Session, task_number_text: str) -> str:
    lookup = normalize_text_spaces(task_number_text)
    task = db.query(tenant_models.Task).filter(tenant_models.Task.task_number.ilike(f"%{lookup}%")).first()
    if not task:
        return f"⚠️ Could not find task: {lookup}"
    task.status = "Completed"
    task.completion_date = date.today().isoformat()
    db.commit()
    return f"✅ Completed {task.task_number}."


def _handle_reply_edit(db: Session, replied_text: str, user_text: str) -> str:
    legacy_ref, task_number = extract_task_identifiers_from_message(replied_text)
    task = None
    if legacy_ref and legacy_ref.isdigit():
        task = db.query(tenant_models.Task).filter(tenant_models.Task.id == int(legacy_ref)).first()
    elif task_number:
        task = db.query(tenant_models.Task).filter(tenant_models.Task.task_number == task_number).first()
    if not task:
        return "⚠️ I can't identify this task from the replied message."

    intent = deterministic_reply_intent(user_text)
    if not intent:
        return "❓ I didn't understand that modification. Try: \"assign to <name>\" or \"delete\"."

    if intent["action"] == "DELETE":
        tn = task.task_number
        db.delete(task)
        db.commit()
        return f"🗑️ Task {tn} deleted."

    fields = intent.get("fields", {})
    if "description" in fields:
        task.description = fields["description"]
    if "assigned_agency" in fields:
        officers = db.query(tenant_models.Employee).filter(tenant_models.Employee.is_active == True).all()
        disp, emp_id = resolve_employee_assignment(officers, fields["assigned_agency"])
        task.assigned_agency = disp
        task.assigned_employee_id = emp_id
    db.commit()
    return f"📝 Task {task.task_number} updated."


@router.post("/webhook/{tenant_id}/{secret}")
async def telegram_webhook(tenant_id: str, secret: str, request: Request, main_db: Session = Depends(get_main_db)):
    org = main_db.query(main_models.Organization).filter(
        main_models.Organization.tenant_id == tenant_id
    ).first()
    # Same 404 whether the org or the secret is wrong — don't help an
    # attacker distinguish a real tenant_id from a made-up one.
    if not org or not org.telegram_webhook_secret or org.telegram_webhook_secret != secret:
        raise HTTPException(status_code=404, detail="Not found")
    if not org.telegram_bot_token_encrypted:
        return {"ok": True}

    bot_token = decrypt_secret(org.telegram_bot_token_encrypted)
    api_key = resolve_gemini_key(org)

    try:
        update = await request.json()
    except Exception:
        return {"ok": True}

    message = update.get("message") or update.get("edited_message")
    if not message or "chat" not in message:
        return {"ok": True}
    chat_id = message["chat"]["id"]

    tenant_db = open_tenant_session(tenant_id)
    try:
        reply_text = _dispatch_message(tenant_db, tenant_id, bot_token, api_key, message)
    except Exception as exc:
        reply_text = f"❌ Error: {exc}"
    finally:
        tenant_db.close()

    if reply_text:
        _send_telegram_message(bot_token, chat_id, reply_text)
    return {"ok": True}


def _dispatch_message(db: Session, tenant_id: str, bot_token: str, api_key: str, message: dict) -> Optional[str]:
    reply_to = message.get("reply_to_message")
    if reply_to:
        replied_text = reply_to.get("text") or reply_to.get("caption") or ""
        legacy_ref, task_number = extract_task_identifiers_from_message(replied_text)
        if legacy_ref or task_number:
            return _handle_reply_edit(db, replied_text, message.get("text") or "")

    text = normalize_text_spaces(message.get("text") or "")
    if text.lower().startswith("check "):
        return _handle_check(db, text[6:])
    if text.lower().startswith("complete "):
        return _handle_complete(db, text[9:])

    if not api_key:
        return "⚠️ This dashboard hasn't set a Gemini API key yet — an admin needs to add one under Settings → Integrations before the bot can read messages."

    photo = message.get("photo")
    document = message.get("document")
    if photo or (document and str(document.get("mime_type", "")).startswith("image/")):
        file_id = photo[-1]["file_id"] if photo else document["file_id"]
        raw = _download_telegram_file(bot_token, file_id)
        if not raw:
            return "❌ Couldn't download that image from Telegram."
        caption = normalize_text_spaces(message.get("caption") or "")
        image_b64 = base64.b64encode(raw).decode("ascii")
        result = _create_tasks_from_gemini(db, api_key, caption, image_b64=image_b64, image_mime="image/jpeg")
        # Best-effort: attach the photo to the most recently created task.
        last_task = db.query(tenant_models.Task).filter(tenant_models.Task.source == "telegram").order_by(tenant_models.Task.id.desc()).first()
        if last_task:
            url = _save_task_image(tenant_id, last_task.id, raw)
            if url:
                last_task.image_url = url
                db.commit()
        return result

    if document:
        return "📎 I can create the task from your caption, but I can't store non-image attachments yet — please add the file from the dashboard instead."

    if not text:
        return None

    return _create_tasks_from_gemini(db, api_key, text)
