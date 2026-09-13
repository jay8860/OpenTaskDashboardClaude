"""
Core message-understanding helpers for the per-tenant Telegram bot
(routers/telegram.py). Adapted from the standalone TaskAdderBot project:
same employee-matching/topic-inference logic, but as pure functions over a
tenant's own Employee/Task rows (direct DB access) instead of HTTP calls to
a dashboard API — there's no self-HTTP hop anymore since the bot lives in
the same process as the dashboard.

Deliberately NOT ported in this pass (see repo README for the follow-up
list): voice message transcription, "new event"/"delete event" free-text
planner commands, Google Drive upload for non-image attachments.
"""
import re
from typing import Optional

import requests

GEMINI_MODEL_CANDIDATES = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"]


def gemini_generate_text(api_key: str, parts: list) -> str:
    """Raw REST call to Gemini generateContent — api_key passed per-call (no
    process-global SDK state) so concurrent requests from different tenants
    can never cross-use each other's key. `parts` is a list of Gemini
    content parts, e.g. [{"text": "..."}] or [{"text": "..."}, {"inlineData": {...}}]."""
    last_error = None
    for model in GEMINI_MODEL_CANDIDATES:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            resp = requests.post(url, json={"contents": [{"parts": parts}]}, timeout=45)
            resp.raise_for_status()
            data = resp.json()
            candidate_parts = data["candidates"][0]["content"]["parts"]
            text = "\n".join(p.get("text", "") for p in candidate_parts if isinstance(p, dict)).strip()
            if text:
                return text
        except Exception as exc:
            last_error = exc
            continue
    raise RuntimeError(f"Gemini request failed for all model candidates: {last_error}")


def strip_json_fences(text: str) -> str:
    text = (text or "").strip()
    if text.startswith("```json"):
        return text[7:-3].strip() if text.endswith("```") else text[7:].strip()
    if text.startswith("```"):
        return text[3:-3].strip() if text.endswith("```") else text[3:].strip()
    return text


def normalize_text_spaces(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip()).strip()


def _officer_display_value(officer) -> str:
    return (officer.display_username or officer.name or "").strip()


def get_officer_prompt_list(officers) -> list:
    mapping = []
    for e in officers:
        name = (e.name or "").strip()
        disp = (e.display_username or "").strip()
        if name and disp:
            mapping.append(f"{name} -> {disp}")
        elif disp:
            mapping.append(disp)
    return mapping or ["Steno"]


def normalize_to_display_name(officers, assigned_name: str) -> str:
    if not assigned_name:
        return ""
    target = assigned_name.lower().strip()

    for e in officers:
        disp = _officer_display_value(e)
        if disp.lower() == target:
            return disp
    for e in officers:
        name = (e.name or "").strip()
        if name.lower() == target:
            return _officer_display_value(e) or name

    target_tokens = set(target.split())
    for e in officers:
        disp = _officer_display_value(e)
        if disp and target_tokens == set(disp.lower().split()):
            return disp
        name = (e.name or "").strip()
        if name and target_tokens == set(name.lower().split()):
            return _officer_display_value(e) or name

    if len(target) > 3:
        for e in officers:
            disp = _officer_display_value(e)
            if disp and target in disp.lower():
                return disp
            name = (e.name or "").strip()
            if name and target in name.lower():
                return _officer_display_value(e) or name

    return assigned_name


def resolve_employee_assignment(officers, assigned_name: str):
    """Returns (assigned_agency_display, employee_id_or_None)."""
    display_name = normalize_to_display_name(officers, assigned_name)
    target = (display_name or "").strip().lower()
    if not target:
        return "", None
    for e in officers:
        disp = _officer_display_value(e).lower()
        name = (e.name or "").strip().lower()
        if target == disp or target == name:
            return _officer_display_value(e) or display_name, e.id
    return display_name, None


_ASSIGNEE_SPLIT_RE = re.compile(
    r"\s*(?:\b(?:and|aur)\b|[&,])\s*|\s+(?:और|तथा|एवं)\s+",
    flags=re.IGNORECASE,
)


def split_assignees(raw_text: str) -> list:
    text = normalize_text_spaces(raw_text or "")
    if not text:
        return []
    parts = [p.strip() for p in _ASSIGNEE_SPLIT_RE.split(text) if p and p.strip()]
    return parts if parts else [text]


def expand_assignee_text(officers, raw_text: str) -> list:
    text = normalize_text_spaces(raw_text or "")
    if not text:
        return []
    parts = split_assignees(text)
    if len(parts) <= 1:
        return [text]
    for extra in parts[1:]:
        _, probe_id = resolve_employee_assignment(officers, extra)
        if not probe_id:
            return [text]
    return parts


def _designation_blob(officer) -> str:
    disp = _officer_display_value(officer)
    name = (officer.name or "").strip()
    return re.sub(r"[^a-z0-9]+", " ", f"{disp} {name}".lower()).strip()


_TOPIC_RULES = [
    (["borewell", "handpump", "hand pump", "water", "pipeline", "piped", "jal", "tap", "drinking water", "phe"], ["phe"]),
    (["solar", "panel", "creda", "inverter", "street light", "streetlight"], ["creda", "solar"]),
    (["electric", "electricity", "transformer", "pole", "meter", "power"], ["cseb", "electric", "power", "creda"]),
    (["road", "bridge", "culvert", "pothole", "pmgsy", "pwd"], ["pmgsy", "pwd", "road"]),
    (["school", "teacher", "attendance", "education", "deo", "adso"], ["deo", "education", "adso"]),
    (["anganwadi", "icds", "nutrition", "wcd", "women", "child"], ["wcd", "icds"]),
    (["health", "hospital", "phc", "chc", "doctor", "medicine"], ["health", "cmho", "bmo"]),
    (["ration", "pds", "food", "supply", "fair price"], ["food", "civil supplies", "pds"]),
    (["police", "fir", "law and order"], ["police"]),
]


def infer_employee_by_topic(officers, task_text: str):
    text = re.sub(r"[^a-z0-9]+", " ", (task_text or "").lower()).strip()
    if not text or not officers:
        return None, None
    for topics, wants in _TOPIC_RULES:
        if any(t in text for t in topics):
            best, best_score = None, 0
            for off in officers:
                blob = _designation_blob(off)
                score = sum(2 for kw in wants if kw in blob)
                if score > best_score:
                    best, best_score = off, score
            if best and best_score > 0:
                return _officer_display_value(best) or None, best.id
    return None, None


def deterministic_reply_intent(user_text: str) -> Optional[dict]:
    """Fast-path parser for common reply-to-edit phrasings, tried before
    falling back to a Gemini call."""
    text = normalize_text_spaces(user_text)
    lowered = text.lower()
    if not text:
        return None
    if re.search(r"\b(delete|remove|cancel)\b", lowered) and not re.search(r"\bdon't\b|\bdo not\b", lowered):
        return {"action": "DELETE"}

    fields = {}
    for pat in [r"change\s+assigned\s+to\s+(.+)$", r"assign(?:ed)?\s+(?:it|this|task)?\s*to\s+(.+)$", r"allocate\s+(?:it|this|task)?\s*to\s+(.+)$"]:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            candidate = normalize_text_spaces(m.group(1)).rstrip(".,;:")
            if candidate:
                fields["assigned_agency"] = candidate
            break

    for pat in [r"chang(?:e|ed)\s+(?:the\s+)?task\s+name\s+to\s+(.+)$", r"rename\s+(?:the\s+)?task\s+to\s+(.+)$", r"rename\s+to\s+(.+)$", r"set\s+task\s+name\s+as\s+(.+)$"]:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            new_name = normalize_text_spaces(m.group(1)).rstrip(".,;:")
            if new_name:
                fields["description"] = new_name
            break

    if fields:
        return {"action": "UPDATE", "fields": fields}
    return None


def extract_task_identifiers_from_message(message_text: str):
    """Returns (legacy_ref_or_None, task_number_or_None) parsed out of a
    previous bot confirmation message that a user replied to."""
    text = (message_text or "").replace("*", "")
    db_match = re.search(r"(?:DB\s*ID|DBID)\s*:?\s*#?(\d+)", text, flags=re.IGNORECASE)
    task_number = None
    id_match = re.search(r"Task ID\s*:?\s*([A-Za-z0-9._-]+)", text, flags=re.IGNORECASE)
    if id_match:
        task_number = id_match.group(1).strip()
    if not task_number:
        tn_match = re.search(r"\b([A-Z]{2,8}-\d{2,6})\b", text)
        if tn_match:
            task_number = tn_match.group(1).strip()
    db_id = db_match.group(1).strip() if db_match else None
    return db_id, task_number
