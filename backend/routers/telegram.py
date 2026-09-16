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

Full feature set: text/photo/voice task creation (English or Hindi),
"check <name>", "complete <task>", reply-to-edit/delete, and "new event -"/
"delete event -" free-text Planner commands.

Changed from the original TaskAdderBot: non-image attachments (PDF, Word,
Excel, ...) are stored as tenant-scoped TaskAttachment rows instead of
uploaded to Google Drive — the original used one shared service account for
every user, which would mean every tenant's files landing in the same Drive
folder with "anyone with the link" access. Storing them the same way the
dashboard's own attachment upload does needs no external credentials and
can't leak between orgs.
"""
import base64
import io
import json
import os
import re
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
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
from services.document_ai import SUPPORTED_EXTENSIONS, extract_text_from_document
from telegram_logic import (
    approx_hour_from_time_text,
    deterministic_reply_intent,
    duration_minutes_between,
    expand_assignee_text,
    extract_task_identifiers_from_message,
    gemini_generate_text,
    get_officer_prompt_list,
    infer_employee_by_topic,
    normalize_text_spaces,
    parse_time_to_24h,
    rank_delete_event_candidates,
    resolve_employee_assignment,
    resolve_event_date_text,
    strip_json_fences,
)

router = APIRouter()

UPLOADS_ROOT = os.path.join(DATA_DIR, "tenant_uploads")

# Mirrors routers/tasks.py's ATTACHMENT_TYPE_BY_EXT so files the bot stores
# show up identically in the dashboard's task attachment list.
ATTACHMENT_TYPE_BY_EXT = {
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image", ".gif": "image", ".heic": "image",
    ".pdf": "pdf",
    ".xlsx": "excel", ".xls": "excel", ".csv": "excel",
    ".docx": "word", ".doc": "word",
    ".pptx": "ppt", ".ppt": "ppt",
    ".txt": "other",
}
MAX_TELEGRAM_ATTACHMENT_BYTES = int(os.getenv("MAX_TASK_ATTACHMENT_BYTES", str(20 * 1024 * 1024)))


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


def _store_task_attachment_bytes(
    db: Session, tenant_id: str, task_id: int, raw_bytes: bytes, filename: str, mime_type: Optional[str],
) -> Optional[str]:
    """Save a downloaded Telegram file as a tenant-scoped TaskAttachment,
    mirroring routers/tasks.py's _store_task_attachment but from raw bytes
    instead of an UploadFile. Returns the served URL, or None on failure."""
    ext = Path(filename or "").suffix.lower()
    file_type = ATTACHMENT_TYPE_BY_EXT.get(ext)
    if not file_type:
        return None
    if len(raw_bytes) > MAX_TELEGRAM_ATTACHMENT_BYTES:
        return None
    try:
        out_dir = os.path.join(UPLOADS_ROOT, tenant_id, "task-attachments")
        os.makedirs(out_dir, exist_ok=True)
        stored_name = f"task_{task_id}_{uuid.uuid4().hex}{ext}"
        with open(os.path.join(out_dir, stored_name), "wb") as out:
            out.write(raw_bytes)
        file_url = f"/uploads/{tenant_id}/task-attachments/{stored_name}"
        db.add(tenant_models.TaskAttachment(
            task_id=task_id,
            file_url=file_url,
            original_filename=filename or stored_name,
            file_type=file_type,
            file_extension=ext,
            file_size=len(raw_bytes),
        ))
        db.commit()
        return file_url
    except Exception:
        db.rollback()
        return None


def _create_tasks_from_gemini(
    db: Session, api_key: str, prompt_input: str,
    media_b64: Optional[str] = None, media_mime: Optional[str] = None,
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

    parts = [{"text": f'Analyze this command: "{prompt_input}"\n\n{intent_prompt}' if not media_b64 else intent_prompt}]
    if media_b64:
        parts.append({"inlineData": {"mimeType": media_mime or "image/jpeg", "data": media_b64}})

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


_NEW_EVENT_TRIGGER_RE = re.compile(r"^new\s+event\b\s*[-:.,]*\s*", flags=re.IGNORECASE)
_DELETE_EVENT_TRIGGER_RE = re.compile(r"^delete\s+event\b\s*[-:.,]*\s*", flags=re.IGNORECASE)


def _format_event_confirmation_line(idx: int, ev: dict, total: int) -> str:
    date_disp = ev.get("date", "") or ""
    try:
        d = datetime.strptime(date_disp, "%Y-%m-%d").date()
        date_disp = d.strftime("%d %b")
    except Exception:
        pass
    start = ev.get("time_slot", "") or ""
    end_disp = "?"
    try:
        sh, sm = [int(x) for x in start.split(":")]
        total_min = sh * 60 + sm + int(ev.get("duration_minutes") or 60)
        eh, em = divmod(total_min % (24 * 60), 60)
        end_disp = f"{eh:02d}:{em:02d}"
    except Exception:
        pass
    title = ev.get("title") or "Meeting"
    prefix = f"{idx}. " if total > 1 else ""
    return f"{prefix}{title} — {date_disp}, {start}–{end_disp}"


def _handle_new_event(db: Session, api_key: str, text_after_trigger: str) -> str:
    """Parses one or more meetings out of free text via Gemini and creates
    them as Confirmed PlannerEvent rows directly in this tenant's DB."""
    raw = normalize_text_spaces(text_after_trigger or "")
    if not raw:
        return (
            'Type: New event - <describe one or more meetings>, e.g. '
            '"New event - schedule a meeting from 5 PM to 6:30 PM on 28th of July, called Education Review meeting"'
        )
    if not api_key:
        return "⚠️ No Gemini API key configured — an admin needs to add one under Settings → Integrations."

    today = date.today()
    prompt = (
        f"You are a smart scheduling assistant. Today is {today.strftime('%Y-%m-%d')} (Year {today.year}).\n\n"
        "Extract every distinct meeting/event mentioned in the user's message below into a JSON list.\n"
        "For EACH event, return an object with: \"title\" (short name, invent one if missing), "
        "\"date\" (resolved to YYYY-MM-DD using today's date for relative/partial phrases), "
        "\"start_time\" (24-hour HH:MM), \"end_time\" (24-hour HH:MM or null), "
        "\"venue\" (string or null), \"attendees\" (short string or null, don't invent).\n\n"
        f'User\'s message:\n"{raw}"\n\n'
        'Return ONLY a JSON list, e.g.: [{"title": "...", "date": "YYYY-MM-DD", "start_time": "HH:MM", '
        '"end_time": "HH:MM" or null, "venue": null, "attendees": "..."}]'
    )
    try:
        raw_response = gemini_generate_text(api_key, [{"text": prompt}])
        parsed = json.loads(strip_json_fences(raw_response))
    except Exception as exc:
        return f"❌ Couldn't understand that event request: {exc}"

    events_raw = [e for e in (parsed if isinstance(parsed, list) else [parsed]) if isinstance(e, dict)]
    if not events_raw:
        return "⚠️ I couldn't find any events to schedule in that message."

    prepared = []
    for e in events_raw:
        date_iso = resolve_event_date_text(e.get("date") or "", today=today) or today.strftime("%Y-%m-%d")
        start_24 = parse_time_to_24h(e.get("start_time") or "") or "10:00"
        end_24 = parse_time_to_24h(e.get("end_time") or "") if e.get("end_time") else None
        duration = duration_minutes_between(start_24, end_24, default_minutes=60)
        venue = (e.get("venue") or "").strip() or None
        attendees = (e.get("attendees") or "").strip() or None
        title = (e.get("title") or "").strip() or (f"Meeting with {attendees or venue}" if (attendees or venue) else "Meeting")
        prepared.append({
            "title": title, "date": date_iso, "time_slot": start_24, "duration_minutes": duration,
            "venue": venue, "attendees": attendees,
        })

    created_lines = []
    for i, ev in enumerate(prepared, 1):
        try:
            event = tenant_models.PlannerEvent(
                title=ev["title"],
                date=date.fromisoformat(ev["date"]),
                time_slot=ev["time_slot"],
                duration_minutes=ev["duration_minutes"],
                event_type="meeting",
                status="Confirmed",
                venue=ev["venue"],
                attendees=ev["attendees"],
                source="telegram",
            )
            db.add(event)
            db.commit()
            created_lines.append(_format_event_confirmation_line(i, ev, len(prepared)))
        except Exception as exc:
            db.rollback()
            created_lines.append(f"{i}. {ev['title']} — failed: {exc}")

    header = "✅ **Event scheduled**" if len(created_lines) == 1 else f"✅ **{len(created_lines)} event(s) scheduled**"
    return header + "\n" + "\n".join(created_lines)


def _format_delete_candidate_line(idx: int, scored: dict) -> str:
    ev = scored["event"]
    date_disp = ev.get("date") or ""
    try:
        d = datetime.strptime(date_disp, "%Y-%m-%d").date()
        date_disp = d.strftime("%d %b %Y")
    except Exception:
        pass
    return f"{idx}. {ev.get('title') or '(untitled)'} — {date_disp} at {ev.get('time_slot') or '?'}"


def _handle_delete_event(db: Session, api_key: str, text_after_trigger: str) -> str:
    """Fuzzy-matches a PlannerEvent described approximately in free text and
    deletes it directly from this tenant's DB. Apple/external-calendar
    synced events (is_locked) are surfaced as not deletable."""
    raw = normalize_text_spaces(text_after_trigger or "")
    if not raw:
        return (
            'Type: Delete event - <describe the event>, e.g. '
            '"Delete event - Education Review meeting on 28th July around 5 PM"'
        )
    if not api_key:
        return "⚠️ No Gemini API key configured — an admin needs to add one under Settings → Integrations."

    today = date.today()
    prompt = (
        f"You are a smart scheduling assistant. Today is {today.strftime('%Y-%m-%d')} (Year {today.year}).\n\n"
        "The user wants to DELETE a Planner event they describe approximately, not by exact ID. "
        "From their message, extract: \"keyword\" (event title/topic to search for), "
        "\"date_text\" (raw date phrase as-is, or null), \"time_text\" (raw approximate time phrase, or null).\n\n"
        f'User\'s message:\n"{raw}"\n\n'
        'Return ONLY a JSON object, e.g.: {"keyword": "...", "date_text": "..." or null, "time_text": "..." or null}'
    )
    try:
        raw_response = gemini_generate_text(api_key, [{"text": prompt}])
        parsed = json.loads(strip_json_fences(raw_response))
    except Exception as exc:
        return f"❌ Couldn't understand that delete request: {exc}"
    if not isinstance(parsed, dict):
        return "⚠️ I couldn't understand which event to delete from that message."

    keyword = (parsed.get("keyword") or "").strip() or raw
    date_text = (parsed.get("date_text") or "").strip()
    time_text = (parsed.get("time_text") or "").strip()
    resolved_date = resolve_event_date_text(date_text, today=today) if date_text else None
    approx_hour = approx_hour_from_time_text(time_text) if time_text else None

    if resolved_date:
        center = date.fromisoformat(resolved_date)
        start_range, end_range = center - timedelta(days=1), center + timedelta(days=1)
    else:
        start_range, end_range = today, today + timedelta(days=30)

    events = db.query(tenant_models.PlannerEvent).filter(
        tenant_models.PlannerEvent.date >= start_range,
        tenant_models.PlannerEvent.date <= end_range,
    ).all()
    event_dicts = [{
        "id": e.id, "title": e.title, "date": str(e.date), "time_slot": e.time_slot,
        "duration_minutes": e.duration_minutes, "is_locked": e.is_locked,
    } for e in events]

    if not event_dicts:
        return "⚠️ No matching event found — no events in that date range."

    ranked = rank_delete_event_candidates(event_dicts, keyword, resolved_date, approx_hour)
    relevant = [s for s in ranked if s["title_score"] >= 0.2 or (resolved_date and s["date_score"] >= 1.0 and s["title_score"] >= 0.1)]
    if not relevant:
        return "⚠️ No matching event found for that description. Please check the date/title and try again."

    best = relevant[0]
    second = relevant[1] if len(relevant) > 1 else None
    is_clear_best = second is None or (best["total_score"] - second["total_score"] >= 0.15 and best["total_score"] >= 0.45)
    if not is_clear_best:
        lines = [_format_delete_candidate_line(i, s) for i, s in enumerate(relevant[:4], 1)]
        return "🤔 Multiple possible matches — please be more specific (e.g. include the exact date):\n" + "\n".join(lines)

    ev = best["event"]
    title, date_disp, time_disp = ev.get("title") or "(untitled)", ev.get("date") or "", ev.get("time_slot") or "?"
    try:
        date_disp = datetime.strptime(date_disp, "%Y-%m-%d").date().strftime("%d %b %Y")
    except Exception:
        pass

    if ev.get("is_locked"):
        return f'🔒 "{title}" on {date_disp} at {time_disp} was synced from an external calendar, so it\'s read-only.'

    event_row = db.query(tenant_models.PlannerEvent).filter(tenant_models.PlannerEvent.id == ev["id"]).first()
    if not event_row:
        return "⚠️ That event was already gone (not found)."
    db.delete(event_row)
    db.commit()
    return f'🗑️ **Event deleted**\n"{title}" — {date_disp} at {time_disp}'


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
    new_event_match = _NEW_EVENT_TRIGGER_RE.match(text)
    if new_event_match:
        return _handle_new_event(db, api_key, text[new_event_match.end():])
    delete_event_match = _DELETE_EVENT_TRIGGER_RE.match(text)
    if delete_event_match:
        return _handle_delete_event(db, api_key, text[delete_event_match.end():])

    if not api_key:
        return "⚠️ This dashboard hasn't set a Gemini API key yet — an admin needs to add one under Settings → Integrations before the bot can read messages."

    voice = message.get("voice")
    if voice:
        raw = _download_telegram_file(bot_token, voice["file_id"])
        if not raw:
            return "❌ Couldn't download that voice note from Telegram."
        audio_b64 = base64.b64encode(raw).decode("ascii")
        return _create_tasks_from_gemini(db, api_key, "", media_b64=audio_b64, media_mime="audio/ogg")

    photo = message.get("photo")
    document = message.get("document")
    is_image_document = document and str(document.get("mime_type", "")).startswith("image/")
    if photo or is_image_document:
        file_id = photo[-1]["file_id"] if photo else document["file_id"]
        raw = _download_telegram_file(bot_token, file_id)
        if not raw:
            return "❌ Couldn't download that image from Telegram."
        caption = normalize_text_spaces(message.get("caption") or "")
        image_b64 = base64.b64encode(raw).decode("ascii")
        result = _create_tasks_from_gemini(db, api_key, caption, media_b64=image_b64, media_mime="image/jpeg")
        # Best-effort: attach the photo to the most recently created task.
        last_task = db.query(tenant_models.Task).filter(tenant_models.Task.source == "telegram").order_by(tenant_models.Task.id.desc()).first()
        if last_task:
            url = _save_task_image(tenant_id, last_task.id, raw)
            if url:
                last_task.image_url = url
                db.commit()
        return result

    if document:
        return _handle_document_attachment(db, tenant_id, bot_token, api_key, document, message)

    if not text:
        return None

    return _create_tasks_from_gemini(db, api_key, text)


def _handle_document_attachment(db: Session, tenant_id: str, bot_token: str, api_key: str, document: dict, message: dict) -> str:
    """Non-image files (PDF/Word/Excel/...): extract text where possible so
    Gemini can read the actual content (not just the caption), create the
    task(s), then store the original file as a tenant-scoped TaskAttachment
    on the most recently created task — see module docstring for why this
    replaces TaskAdderBot's Google Drive upload."""
    filename = document.get("file_name") or "attachment"
    ext = Path(filename).suffix.lower()
    caption = normalize_text_spaces(message.get("caption") or "")

    raw = _download_telegram_file(bot_token, document["file_id"])
    if not raw:
        return "❌ Couldn't download that file from Telegram."

    prompt_source = caption
    if ext in SUPPORTED_EXTENSIONS:
        tmp_path = os.path.join(UPLOADS_ROOT, f"_telegram_tmp_{uuid.uuid4().hex}{ext}")
        try:
            os.makedirs(UPLOADS_ROOT, exist_ok=True)
            with open(tmp_path, "wb") as f:
                f.write(raw)
            extracted_text, _truncated = extract_text_from_document(tmp_path, ext)
            if extracted_text:
                prompt_source = f"{caption}\n\nDocument content:\n{extracted_text}" if caption else extracted_text
        except Exception:
            pass  # fall back to caption-only if extraction fails
        finally:
            try:
                os.remove(tmp_path)
            except Exception:
                pass

    if not prompt_source.strip():
        return "📎 Saved — add a caption describing what to do with this file so I can create a task from it."

    result = _create_tasks_from_gemini(db, api_key, prompt_source)

    last_task = db.query(tenant_models.Task).filter(
        tenant_models.Task.source == "telegram"
    ).order_by(tenant_models.Task.id.desc()).first()
    if last_task:
        attached = _store_task_attachment_bytes(db, tenant_id, last_task.id, raw, filename, document.get("mime_type"))
        if attached:
            result += "\n📎 File attached to the task."
    return result
