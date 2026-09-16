"""
Core message-understanding helpers for the per-tenant Telegram bot
(routers/telegram.py). Adapted from the standalone TaskAdderBot project:
same employee-matching/topic-inference/date-time-parsing logic, but as pure
functions over a tenant's own Employee/Task/PlannerEvent rows (direct DB
access) instead of HTTP calls to a dashboard API — there's no self-HTTP hop
anymore since the bot lives in the same process as the dashboard.

Deliberately NOT ported in this pass (see repo README for the follow-up
list): Google Drive upload for non-image attachments — those are now stored
as tenant-scoped TaskAttachment rows instead (see routers/telegram.py),
which needs no external credentials and can't leak one org's files into
another's Drive folder the way a single shared service account would.
"""
import datetime
import difflib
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


# ─── "new event" / "delete event" free-text planner commands ────────────────

def _parse_date_text_to_iso(value: str) -> Optional[str]:
    text = normalize_text_spaces(value).rstrip(".,;:")
    if not text:
        return None
    formats = ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d %b %Y", "%d %B %Y"]
    for fmt in formats:
        try:
            return datetime.datetime.strptime(text, fmt).date().strftime("%Y-%m-%d")
        except Exception:
            pass
    m = re.match(r"^(\d{1,2})[/-](\d{1,2})$", text)
    if m:
        day, month = int(m.group(1)), int(m.group(2))
        try:
            return datetime.date(datetime.date.today().year, month, day).strftime("%Y-%m-%d")
        except Exception:
            return None
    m2 = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})$", text)
    if m2:
        day, month, year = int(m2.group(1)), int(m2.group(2)), int(m2.group(3))
        if year < 100:
            year += 2000
        try:
            return datetime.date(year, month, day).strftime("%Y-%m-%d")
        except Exception:
            return None
    return None


_MONTH_NAME_TO_NUM = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}

_WEEKDAY_NAME_TO_NUM = {
    "monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1,
    "wednesday": 2, "wed": 2, "thursday": 3, "thu": 3, "thurs": 3,
    "friday": 4, "fri": 4, "saturday": 5, "sat": 5, "sunday": 6, "sun": 6,
}


def resolve_event_date_text(value: str, today: Optional[datetime.date] = None) -> Optional[str]:
    """Resolve a date expression ('28th of July', 'next Monday', already-ISO)
    into an ISO YYYY-MM-DD string, assuming the current year unless that
    would place the date clearly in the past."""
    text = normalize_text_spaces(value or "")
    if not text:
        return None
    today = today or datetime.date.today()
    lowered_text = text.lower().rstrip(".,;:")

    relative_day_map = {"today": 0, "tonight": 0, "tomorrow": 1, "tmrw": 1, "tmr": 1, "day after tomorrow": 2}
    if lowered_text in relative_day_map:
        return (today + datetime.timedelta(days=relative_day_map[lowered_text])).strftime("%Y-%m-%d")

    weekday_pattern = "|".join(sorted(_WEEKDAY_NAME_TO_NUM.keys(), key=len, reverse=True))
    weekday_match = re.match(r"^(next\s+|this\s+|coming\s+)?(" + weekday_pattern + r")$", lowered_text)
    if weekday_match:
        modifier = (weekday_match.group(1) or "").strip()
        target_weekday = _WEEKDAY_NAME_TO_NUM[weekday_match.group(2)]
        days_ahead = (target_weekday - today.weekday()) % 7
        if modifier == "next" and days_ahead == 0:
            days_ahead = 7
        return (today + datetime.timedelta(days=days_ahead)).strftime("%Y-%m-%d")

    iso_match = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", text)
    if iso_match:
        try:
            y, m, d = int(iso_match.group(1)), int(iso_match.group(2)), int(iso_match.group(3))
            return datetime.date(y, m, d).strftime("%Y-%m-%d")
        except Exception:
            pass

    generic = _parse_date_text_to_iso(text)
    if generic:
        return generic

    cleaned = re.sub(r"\b(\d+)(st|nd|rd|th)\b", r"\1", text, flags=re.IGNORECASE).replace(" of ", " ")
    m = re.match(r"^(\d{1,2})\s+([A-Za-z]+)(?:\s+(\d{4}))?$", cleaned, flags=re.IGNORECASE)
    if m:
        day, month_name, year = m.group(1), m.group(2), m.group(3)
    else:
        m = re.match(r"^([A-Za-z]+)\s+(\d{1,2})(?:\s+(\d{4}))?$", cleaned, flags=re.IGNORECASE)
        if not m:
            return None
        month_name, day, year = m.group(1), m.group(2), m.group(3)

    month_num = _MONTH_NAME_TO_NUM.get(month_name.lower())
    if not month_num:
        return None
    try:
        day_num, year_num = int(day), (int(year) if year else today.year)
        candidate = datetime.date(year_num, month_num, day_num)
        if not year and (today - candidate).days > 210:
            candidate = datetime.date(year_num + 1, month_num, day_num)
        return candidate.strftime("%Y-%m-%d")
    except Exception:
        return None


def parse_time_to_24h(value: str) -> Optional[str]:
    """Normalize a time expression ('5 PM', '17:00', '5pm') to 24h 'HH:MM'."""
    text = normalize_text_spaces(value or "").upper().replace(".", "")
    if not text:
        return None
    m24 = re.match(r"^(\d{1,2}):(\d{2})$", text)
    if m24:
        h, mnt = int(m24.group(1)), int(m24.group(2))
        if 0 <= h <= 23 and 0 <= mnt <= 59:
            return f"{h:02d}:{mnt:02d}"
    m = re.match(r"^(\d{1,2})(?::(\d{2}))?\s*(AM|PM)$", text)
    if not m:
        return None
    hour = int(m.group(1))
    minute = int(m.group(2)) if m.group(2) else 0
    if hour == 12:
        hour = 0
    if m.group(3) == "PM":
        hour += 12
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return f"{hour:02d}:{minute:02d}"


_VAGUE_TIME_PERIOD_TO_HOUR = {
    "morning": 10, "afternoon": 14, "evening": 17, "night": 19,
    "tonight": 19, "noon": 12, "midday": 12, "midnight": 0,
}


def approx_hour_from_time_text(value: str) -> Optional[int]:
    text = normalize_text_spaces(value or "").lower()
    if not text:
        return None
    exact = parse_time_to_24h(text)
    if exact:
        try:
            return int(exact.split(":")[0])
        except Exception:
            pass
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", text, flags=re.IGNORECASE)
    if m:
        parsed = parse_time_to_24h(m.group(0))
        if parsed:
            try:
                return int(parsed.split(":")[0])
            except Exception:
                pass
    for period, hour in _VAGUE_TIME_PERIOD_TO_HOUR.items():
        if period in text:
            return hour
    return None


def duration_minutes_between(start_hhmm: str, end_hhmm: Optional[str], default_minutes: int = 60) -> int:
    if not end_hhmm or not start_hhmm:
        return default_minutes
    try:
        sh, sm = [int(x) for x in start_hhmm.split(":")]
        eh, em = [int(x) for x in end_hhmm.split(":")]
        delta = (eh * 60 + em) - (sh * 60 + sm)
        return delta if delta > 0 else default_minutes
    except Exception:
        return default_minutes


def title_similarity_score(keyword: str, title: str) -> float:
    kw = (keyword or "").strip().lower()
    ttl = (title or "").strip().lower()
    if not kw or not ttl:
        return 0.0
    ratio = difflib.SequenceMatcher(None, kw, ttl).ratio()
    kw_tokens = set(re.findall(r"[a-z0-9]+", kw))
    ttl_tokens = set(re.findall(r"[a-z0-9]+", ttl))
    overlap = (len(kw_tokens & ttl_tokens) / len(kw_tokens)) if kw_tokens else 0.0
    score = (0.55 * ratio) + (0.45 * overlap)
    if kw in ttl or ttl in kw:
        score = max(score, 0.9)
    return min(score, 1.0)


def score_delete_event_candidate(event: dict, keyword: str, resolved_date: Optional[str], approx_hour: Optional[int]) -> dict:
    title_score = title_similarity_score(keyword, event.get("title") or "")
    date_score = 0.0
    event_date = event.get("date") or ""
    if resolved_date:
        if event_date == resolved_date:
            date_score = 1.0
        else:
            try:
                d1 = datetime.datetime.strptime(event_date, "%Y-%m-%d").date()
                d2 = datetime.datetime.strptime(resolved_date, "%Y-%m-%d").date()
                date_score = 0.3 if abs((d1 - d2).days) <= 1 else 0.0
            except Exception:
                date_score = 0.0
    time_score = 0.0
    if approx_hour is not None:
        try:
            event_hour = int(str(event.get("time_slot") or "").split(":")[0])
            diff = min(abs(event_hour - approx_hour), 24 - abs(event_hour - approx_hour))
            time_score = max(0.0, 1.0 - (diff / 12.0))
        except Exception:
            time_score = 0.0
    title_weight = 0.55
    date_weight = 0.30 if resolved_date else 0.0
    time_weight = 0.15 if approx_hour is not None else 0.0
    used_weight = title_weight + date_weight + time_weight or 1.0
    total_score = ((title_score * title_weight) + (date_score * date_weight) + (time_score * time_weight)) / used_weight
    return {"event": event, "total_score": total_score, "title_score": title_score, "date_score": date_score, "time_score": time_score}


def rank_delete_event_candidates(events: list, keyword: str, resolved_date: Optional[str], approx_hour: Optional[int]) -> list:
    scored = [score_delete_event_candidate(e, keyword, resolved_date, approx_hour) for e in (events or [])]
    scored.sort(key=lambda s: s["total_score"], reverse=True)
    return scored
