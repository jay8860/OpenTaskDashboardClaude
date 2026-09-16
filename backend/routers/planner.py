from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session
from sqlalchemy import or_
from pydantic import BaseModel
from typing import Optional, List, Dict, Set
from datetime import date as DateValue, datetime, timedelta, timezone
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from urllib.parse import urlparse, urlunparse
import hashlib
import json
import logging
import re
import secrets

from database import get_db
from tenant_auth import get_current_user_optional
import tenant_models as models

router = APIRouter()

DEFAULT_RECURRING_BLOCKS = [
    {"name": "Filework Time", "days": [1, 2, 3, 4, 5], "start": "17:00", "end": "18:00", "color": "violet"},
]
VALID_STATUSES = {"Draft", "Confirmed", "Cancelled"}
VALID_EVENT_TYPES = {"meeting", "review", "task", "reminder", "field-visit", "other"}

def _audit_log(
    db: Session,
    actor: Optional[models.User],
    action: str,
    target_id: Optional[int],
    summary: str,
    changes: Optional[dict] = None,
) -> None:
    if not actor:
        return
    try:
        row = models.AuditLog(
            actor_user_id=actor.id,
            actor_username=getattr(actor, "username", None),
            actor_role=getattr(actor, "role", None),
            target_type="planner_event",
            target_id=target_id,
            action=action,
            summary=summary,
            changes_json=(json.dumps(changes) if changes else None),
        )
        db.add(row)
    except Exception:
        # Never block planner flow due to audit logging.
        pass


class RecurringBlock(BaseModel):
    name: str
    days: List[int] = []
    start: str
    end: str
    color: Optional[str] = "violet"


class PlannerSettingsUpdate(BaseModel):
    slot_minutes: Optional[int] = None
    slot_gap_minutes: Optional[int] = None
    day_start: Optional[str] = None
    day_end: Optional[str] = None
    lunch_start: Optional[str] = None
    lunch_end: Optional[str] = None
    timezone: Optional[str] = None
    apple_ics_url: Optional[str] = None
    recurring_blocks: Optional[List[RecurringBlock]] = None


class EventCreate(BaseModel):
    title: str
    date: DateValue
    time_slot: Optional[str] = None
    duration_minutes: Optional[int] = 30
    event_type: Optional[str] = "meeting"
    status: Optional[str] = "Draft"
    color: Optional[str] = "indigo"
    description: Optional[str] = None
    venue: Optional[str] = None
    attendees: Optional[str] = None
    department_id: Optional[int] = None
    department_meeting_id: Optional[int] = None
    review_session_id: Optional[int] = None
    source: Optional[str] = "manual"


class EventUpdate(BaseModel):
    title: Optional[str] = None
    date: Optional[DateValue] = None
    time_slot: Optional[str] = None
    duration_minutes: Optional[int] = None
    event_type: Optional[str] = None
    status: Optional[str] = None
    color: Optional[str] = None
    description: Optional[str] = None
    venue: Optional[str] = None
    attendees: Optional[str] = None
    department_id: Optional[int] = None
    department_meeting_id: Optional[int] = None
    source: Optional[str] = None


class IcsSyncRequest(BaseModel):
    start_date: Optional[DateValue] = None
    end_date: Optional[DateValue] = None
    ics_url: Optional[str] = None


def _safe_json_list(value: Optional[str], fallback: list) -> list:
    if not value:
        return fallback
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, list) else fallback
    except Exception:
        return fallback


def _generate_export_token() -> str:
    return secrets.token_urlsafe(24)


def _normalize_status(value: Optional[str]) -> str:
    val = (value or "").strip().lower()
    if val in {"confirmed", "confirm", "done"}:
        return "Confirmed"
    if val in {"cancelled", "canceled"}:
        return "Cancelled"
    return "Draft"


def _normalize_event_type(value: Optional[str]) -> str:
    val = (value or "meeting").strip().lower()
    return val if val in VALID_EVENT_TYPES else "other"


def _normalize_time(value: Optional[str], fallback: str = "10:00") -> str:
    text = (value or "").strip()
    if re.fullmatch(r"\d{2}:\d{2}", text):
        h, m = text.split(":")
        hi = int(h)
        mi = int(m)
        if 0 <= hi <= 23 and 0 <= mi <= 59:
            return f"{hi:02d}:{mi:02d}"
    return fallback


def _get_or_create_settings(db: Session) -> models.PlannerSettings:
    settings = db.query(models.PlannerSettings).first()
    if settings:
        changed = False
        if not settings.recurring_blocks:
            settings.recurring_blocks = json.dumps(DEFAULT_RECURRING_BLOCKS)
            changed = True
        if settings.slot_minutes is None:
            settings.slot_minutes = 30
            changed = True
        if settings.slot_gap_minutes is None:
            settings.slot_gap_minutes = 15
            changed = True
        if not settings.day_start:
            settings.day_start = "10:00"
            changed = True
        if not settings.day_end:
            settings.day_end = "18:00"
            changed = True
        if not settings.lunch_start:
            settings.lunch_start = "13:30"
            changed = True
        if not settings.lunch_end:
            settings.lunch_end = "14:30"
            changed = True
        if not settings.outbound_ics_token:
            settings.outbound_ics_token = _generate_export_token()
            changed = True
        if changed:
            db.commit()
            db.refresh(settings)
        return settings

    settings = models.PlannerSettings(
        slot_minutes=30,
        slot_gap_minutes=15,
        day_start="10:00",
        day_end="18:00",
        lunch_start="13:30",
        lunch_end="14:30",
        timezone="Asia/Kolkata",
        outbound_ics_token=_generate_export_token(),
        recurring_blocks=json.dumps(DEFAULT_RECURRING_BLOCKS),
    )
    db.add(settings)
    db.commit()
    db.refresh(settings)
    return settings


def _serialize_settings(settings: models.PlannerSettings) -> dict:
    return {
        "id": settings.id,
        "slot_minutes": settings.slot_minutes or 30,
        "slot_gap_minutes": settings.slot_gap_minutes if settings.slot_gap_minutes is not None else 15,
        "day_start": settings.day_start or "10:00",
        "day_end": settings.day_end or "18:00",
        "lunch_start": settings.lunch_start or "13:30",
        "lunch_end": settings.lunch_end or "14:30",
        "timezone": settings.timezone or "Asia/Kolkata",
        "apple_ics_url": settings.apple_ics_url,
        "outbound_ics_token": settings.outbound_ics_token,
        "recurring_blocks": _safe_json_list(settings.recurring_blocks, DEFAULT_RECURRING_BLOCKS),
        "last_ics_sync_at": settings.last_ics_sync_at.isoformat() if settings.last_ics_sync_at else None,
    }


def _serialize_event(
    event: models.PlannerEvent,
    dept_name: Optional[str] = None,
    field_visit_draft_id: Optional[int] = None,
) -> dict:
    return {
        "id": event.id,
        "title": event.title,
        "date": str(event.date),
        "time_slot": event.time_slot,
        "duration_minutes": event.duration_minutes,
        "event_type": event.event_type,
        "status": _normalize_status(event.status),
        "color": event.color,
        "description": event.description,
        "venue": event.venue,
        "attendees": event.attendees,
        "department_id": event.department_id,
        "department_name": dept_name,
        "department_meeting_id": event.department_meeting_id,
        "field_visit_draft_id": field_visit_draft_id,
        "review_session_id": event.review_session_id,
        "source": event.source,
        "external_uid": event.external_uid,
        "external_calendar": event.external_calendar,
        "is_locked": bool(event.is_locked),
        "workspace_route": (
            f"/departments/{event.department_id}/meetings/{event.department_meeting_id}"
            if event.department_id and event.department_meeting_id
            else None
        ),
        "created_at": event.created_at.isoformat() if event.created_at else None,
        "updated_at": event.updated_at.isoformat() if event.updated_at else None,
    }


def _build_agenda_snapshot(db: Session, department_id: int) -> str:
    open_points = db.query(models.AgendaPoint).filter(
        models.AgendaPoint.department_id == department_id,
        models.AgendaPoint.status == "Open"
    ).order_by(models.AgendaPoint.order_index).all()
    return json.dumps([{"title": ap.title, "details": ap.details} for ap in open_points])


def _sync_department_meeting_from_event(event: models.PlannerEvent, db: Session):
    is_meeting = _normalize_event_type(event.event_type) in {"meeting", "review"}
    planner_status = _normalize_status(event.status)
    if not (is_meeting and event.department_id):
        return

    meeting = None
    if event.department_meeting_id:
        meeting = db.query(models.DepartmentMeeting).filter(
            models.DepartmentMeeting.id == event.department_meeting_id,
            models.DepartmentMeeting.department_id == event.department_id
        ).first()
        if not meeting:
            event.department_meeting_id = None

    if not meeting:
        meeting = models.DepartmentMeeting(
            department_id=event.department_id,
            scheduled_date=event.date,
            scheduled_time=event.time_slot,
            venue=event.venue,
            attendees=event.attendees,
            notes=event.description,
            status="Cancelled" if planner_status == "Cancelled" else "Scheduled",
            agenda_snapshot=_build_agenda_snapshot(db, event.department_id),
            action_table_columns='["Action Point","Owner","Timeline","Status","Remarks"]',
            action_table_rows="[]",
        )
        db.add(meeting)
        db.flush()
        event.department_meeting_id = meeting.id
    else:
        meeting.scheduled_date = event.date
        meeting.scheduled_time = event.time_slot
        meeting.venue = event.venue
        meeting.attendees = event.attendees
        if event.description and not meeting.notes:
            meeting.notes = event.description
        if planner_status == "Cancelled":
            meeting.status = "Cancelled"
        elif meeting.status != "Done":
            meeting.status = "Scheduled"

    if (event.source or "") != "external_calendar":
        event.source = "department_meeting"


def _extract_first_non_empty_line(text: Optional[str]) -> Optional[str]:
    for raw in (text or "").splitlines():
        line = raw.strip()
        if line:
            return line
    return None


def _sync_field_visit_draft_from_event(event: models.PlannerEvent, db: Session) -> Optional[int]:
    if event.is_locked:
        return None

    normalized_type = _normalize_event_type(event.event_type)
    linked_draft = db.query(models.FieldVisitDraft).filter(
        models.FieldVisitDraft.planner_event_id == event.id
    ).first()
    if not linked_draft:
        source_text = (event.source or "").strip()
        source_match = re.match(r"^field_visit_draft:(\d+)$", source_text)
        if source_match:
            source_draft_id = int(source_match.group(1))
            linked_draft = db.query(models.FieldVisitDraft).filter(
                models.FieldVisitDraft.id == source_draft_id
            ).first()

    if normalized_type != "field-visit":
        if linked_draft:
            linked_draft.planner_event_id = None
            linked_draft.status = "Draft"
            linked_draft.planned_date = None
            linked_draft.planned_time = None
        return None

    visit_note = (event.description or "").strip()
    first_line = _extract_first_non_empty_line(visit_note)
    location_hint = (event.venue or "").strip() or (first_line or "")
    desired_status = "Planned" if _normalize_status(event.status) != "Cancelled" else "Draft"

    if not linked_draft:
        linked_draft = db.query(models.FieldVisitDraft).filter(
            models.FieldVisitDraft.planner_event_id == None,
            models.FieldVisitDraft.title == event.title,
            models.FieldVisitDraft.planned_date == event.date,
            models.FieldVisitDraft.planned_time == event.time_slot,
        ).order_by(models.FieldVisitDraft.updated_at.desc()).first()

    if linked_draft:
        linked_draft.title = event.title
        linked_draft.department_id = event.department_id
        linked_draft.est_duration_minutes = max(30, int(event.duration_minutes or 30))
        linked_draft.planned_date = event.date
        linked_draft.planned_time = event.time_slot
        linked_draft.status = desired_status
        linked_draft.planner_event_id = event.id
        if visit_note:
            linked_draft.visit_places_note = visit_note
            linked_draft.focus_points = visit_note
        if event.attendees:
            linked_draft.people_going = event.attendees
        if location_hint:
            linked_draft.location = location_hint
        return linked_draft.id

    max_order_row = db.query(models.FieldVisitDraft.order_index).order_by(
        models.FieldVisitDraft.order_index.desc()
    ).first()
    next_order = ((max_order_row[0] if max_order_row and max_order_row[0] is not None else 0) + 1)
    new_draft = models.FieldVisitDraft(
        title=event.title or "Field Visit",
        theme="General",
        location=location_hint or None,
        department_id=event.department_id,
        focus_points=visit_note or None,
        est_duration_minutes=max(30, int(event.duration_minutes or 30)),
        planned_date=event.date,
        planned_time=event.time_slot,
        visit_places_note=visit_note or None,
        people_going=event.attendees or None,
        status=desired_status,
        order_index=next_order,
        planner_event_id=event.id,
    )
    db.add(new_draft)
    db.flush()
    return new_draft.id


def _unfold_ics_lines(raw_text: str) -> List[str]:
    lines = raw_text.splitlines()
    unfolded: List[str] = []
    for line in lines:
        if not unfolded:
            unfolded.append(line.rstrip("\r"))
            continue
        if line.startswith(" ") or line.startswith("\t"):
            unfolded[-1] += line[1:].rstrip("\r")
        else:
            unfolded.append(line.rstrip("\r"))
    return unfolded


def _parse_ics_dt(value: str) -> Optional[datetime]:
    text = (value or "").strip()
    if not text:
        return None
    try:
        if re.fullmatch(r"\d{8}$", text):
            return datetime.strptime(text, "%Y%m%d")
        if text.endswith("Z"):
            return datetime.strptime(text, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
        if re.fullmatch(r"\d{8}T\d{6}[+-]\d{4}$", text):
            return datetime.strptime(text, "%Y%m%dT%H%M%S%z").astimezone().replace(tzinfo=None)
        if re.fullmatch(r"\d{8}T\d{4}[+-]\d{4}$", text):
            return datetime.strptime(text, "%Y%m%dT%H%M%z").astimezone().replace(tzinfo=None)
        if re.fullmatch(r"\d{8}T\d{6}$", text):
            return datetime.strptime(text, "%Y%m%dT%H%M%S")
        if re.fullmatch(r"\d{8}T\d{4}$", text):
            return datetime.strptime(text, "%Y%m%dT%H%M")
    except Exception:
        return None
    return None


ICS_WEEKDAY_MAP = {
    "MO": 0,
    "TU": 1,
    "WE": 2,
    "TH": 3,
    "FR": 4,
    "SA": 5,
    "SU": 6,
}


def _parse_ics_rrule(value: Optional[str]) -> Dict[str, str]:
    rules: Dict[str, str] = {}
    for chunk in str(value or "").split(";"):
        if "=" not in chunk:
            continue
        k, v = chunk.split("=", 1)
        key = k.strip().upper()
        val = v.strip()
        if key and val:
            rules[key] = val
    return rules


def _parse_ics_byday(value: Optional[str]) -> List[int]:
    days: List[int] = []
    for token in str(value or "").split(","):
        item = token.strip().upper()
        if not item:
            continue
        # BYDAY may include ordinals like -1SU / 1MO. Keep trailing day code.
        day_code = item[-2:]
        if day_code in ICS_WEEKDAY_MAP:
            days.append(ICS_WEEKDAY_MAP[day_code])
    return sorted(set(days))


def _parse_ics_exdates(values: List[str]) -> tuple[Set[DateValue], Set[datetime]]:
    out_dates: Set[DateValue] = set()
    out_datetimes: Set[datetime] = set()
    for row in values or []:
        for token in str(row or "").split(","):
            parsed = _parse_ics_dt(token)
            if not parsed:
                continue
            out_dates.add(parsed.date())
            out_datetimes.add(parsed.replace(second=0, microsecond=0))
    return out_dates, out_datetimes


def _is_matching_ics_occurrence(
    candidate_date: DateValue,
    base_date: DateValue,
    freq: str,
    interval: int,
    byday: List[int],
    base_weekday: int,
) -> bool:
    if candidate_date < base_date:
        return False

    delta_days = (candidate_date - base_date).days
    if freq == "DAILY":
        if delta_days % interval != 0:
            return False
        if byday and candidate_date.weekday() not in byday:
            return False
        return True

    if freq == "WEEKLY":
        weeks_since = delta_days // 7
        if weeks_since % interval != 0:
            return False
        allowed = byday or [base_weekday]
        return candidate_date.weekday() in allowed

    if freq == "MONTHLY":
        months_since = (candidate_date.year - base_date.year) * 12 + (candidate_date.month - base_date.month)
        if months_since < 0 or months_since % interval != 0:
            return False
        if candidate_date.day != base_date.day:
            return False
        if byday and candidate_date.weekday() not in byday:
            return False
        return True

    if freq == "YEARLY":
        years_since = candidate_date.year - base_date.year
        if years_since < 0 or years_since % interval != 0:
            return False
        if candidate_date.month != base_date.month or candidate_date.day != base_date.day:
            return False
        if byday and candidate_date.weekday() not in byday:
            return False
        return True

    return candidate_date == base_date


def _expand_ics_occurrences(
    dt_start: datetime,
    dt_end: datetime,
    rrule_text: Optional[str],
    exdate_values: List[str],
    start_date: DateValue,
    end_date: DateValue,
) -> List[tuple[datetime, datetime]]:
    duration = dt_end - dt_start
    if duration.total_seconds() <= 0:
        duration = timedelta(minutes=30)

    exdate_days, exdate_datetimes = _parse_ics_exdates(exdate_values)
    rules = _parse_ics_rrule(rrule_text)
    freq = rules.get("FREQ", "").upper()

    if not freq:
        if dt_start.date() < start_date or dt_start.date() > end_date:
            return []
        if dt_start.date() in exdate_days or dt_start.replace(second=0, microsecond=0) in exdate_datetimes:
            return []
        return [(dt_start, dt_start + duration)]
    if freq not in {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}:
        if dt_start.date() < start_date or dt_start.date() > end_date:
            return []
        if dt_start.date() in exdate_days or dt_start.replace(second=0, microsecond=0) in exdate_datetimes:
            return []
        return [(dt_start, dt_start + duration)]

    try:
        interval = max(1, int(rules.get("INTERVAL", "1")))
    except Exception:
        interval = 1
    try:
        count_limit = max(0, int(rules.get("COUNT", "0")))
    except Exception:
        count_limit = 0
    until_dt = _parse_ics_dt(rules.get("UNTIL", ""))
    byday = _parse_ics_byday(rules.get("BYDAY", ""))

    max_date = end_date
    if until_dt and until_dt.date() < max_date:
        max_date = until_dt.date()
    if max_date < dt_start.date():
        return []

    occurrences: List[tuple[datetime, datetime]] = []
    emitted = 0
    cursor = dt_start.date()
    while cursor <= max_date:
        if _is_matching_ics_occurrence(
            cursor,
            dt_start.date(),
            freq,
            interval,
            byday,
            dt_start.weekday(),
        ):
            occ_start = datetime.combine(cursor, dt_start.time())
            if occ_start >= dt_start:
                emitted += 1
                if count_limit and emitted > count_limit:
                    break
                if until_dt and occ_start > until_dt:
                    cursor += timedelta(days=1)
                    continue
                normalized = occ_start.replace(second=0, microsecond=0)
                if normalized in exdate_datetimes or occ_start.date() in exdate_days:
                    cursor += timedelta(days=1)
                    continue
                if start_date <= occ_start.date() <= end_date:
                    occurrences.append((occ_start, occ_start + duration))
        cursor += timedelta(days=1)

    return occurrences


def _fetch_ics_text(url: str) -> str:
    request = Request(_normalize_ics_url(url), headers={"User-Agent": "GovernanceDashboard/1.0"})
    with urlopen(request, timeout=20) as resp:
        raw = resp.read()
    for enc in ("utf-8", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors="ignore")


def _normalize_ics_url(url: Optional[str]) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""

    if raw.startswith("//"):
        return f"https:{raw}"
    if "://" not in raw:
        return f"https://{raw}"

    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme in {"webcal", "webcals"}:
        parsed = parsed._replace(scheme="https")
        return urlunparse(parsed)
    return raw


def _parse_ics_events(raw_text: str, start_date: DateValue, end_date: DateValue, default_day_start: str) -> List[dict]:
    lines = _unfold_ics_lines(raw_text)
    in_event = False
    current: dict = {}
    parsed: List[dict] = []

    for line in lines:
        if line == "BEGIN:VEVENT":
            in_event = True
            current = {}
            continue
        if line == "END:VEVENT":
            in_event = False
            uid = (current.get("UID") or "").strip() or f"event-{len(parsed) + 1}"
            summary = (current.get("SUMMARY") or "").strip() or "Busy"
            description = (current.get("DESCRIPTION") or "").replace("\\n", "\n").strip() or None
            location = (current.get("LOCATION") or "").strip() or None

            dt_start = _parse_ics_dt(current.get("DTSTART") or "")
            dt_end = _parse_ics_dt(current.get("DTEND") or "")
            if not dt_start:
                continue
            if not dt_end:
                dt_end = dt_start + timedelta(minutes=30)

            occurrences = _expand_ics_occurrences(
                dt_start=dt_start,
                dt_end=dt_end,
                rrule_text=current.get("RRULE"),
                exdate_values=current.get("EXDATE") or [],
                start_date=start_date,
                end_date=end_date,
            )

            for occ_start, occ_end in occurrences:
                event_date = occ_start.date()
                time_slot = occ_start.strftime("%H:%M") if occ_start.time() != datetime.min.time() else default_day_start
                duration = max(30, int((occ_end - occ_start).total_seconds() // 60 or 30))
                occurrence_uid = f"{uid}::{occ_start.isoformat()}"

                parsed.append({
                    "title": summary,
                    "date": event_date,
                    "time_slot": time_slot,
                    "duration_minutes": duration,
                    "event_type": "other",
                    "status": "Confirmed",
                    "color": "sky",
                    "description": description,
                    "venue": location,
                    "attendees": None,
                    "source": "external_calendar",
                    "external_uid": occurrence_uid,
                    "external_calendar": "Apple Calendar",
                    "is_locked": True,
                })
            current = {}
            continue

        if not in_event or ":" not in line:
            continue

        key_part, value = line.split(":", 1)
        prop_name = key_part.split(";", 1)[0].upper()
        if prop_name in {"UID", "SUMMARY", "DESCRIPTION", "DTSTART", "DTEND", "LOCATION", "RRULE"}:
            current[prop_name] = value
        elif prop_name == "EXDATE":
            current.setdefault("EXDATE", []).append(value)

    return parsed


@router.get("/settings")
def get_planner_settings(db: Session = Depends(get_db)):
    settings = _get_or_create_settings(db)
    return _serialize_settings(settings)


@router.put("/settings")
def update_planner_settings(data: PlannerSettingsUpdate, db: Session = Depends(get_db)):
    settings = _get_or_create_settings(db)
    payload = data.dict(exclude_none=True)

    if "slot_minutes" in payload:
        payload["slot_minutes"] = max(15, int(payload["slot_minutes"]))
    if "slot_gap_minutes" in payload:
        payload["slot_gap_minutes"] = max(0, int(payload["slot_gap_minutes"]))
    if "day_start" in payload:
        payload["day_start"] = _normalize_time(payload["day_start"], "10:00")
    if "day_end" in payload:
        payload["day_end"] = _normalize_time(payload["day_end"], "18:00")
    if "lunch_start" in payload:
        payload["lunch_start"] = _normalize_time(payload["lunch_start"], "13:30")
    if "lunch_end" in payload:
        payload["lunch_end"] = _normalize_time(payload["lunch_end"], "14:30")
    if "apple_ics_url" in payload:
        normalized = _normalize_ics_url(payload["apple_ics_url"])
        payload["apple_ics_url"] = normalized or None
    if "recurring_blocks" in payload:
        payload["recurring_blocks"] = json.dumps(payload["recurring_blocks"] or DEFAULT_RECURRING_BLOCKS)

    for k, v in payload.items():
        setattr(settings, k, v)
    db.commit()
    db.refresh(settings)
    return _serialize_settings(settings)


@router.post("/settings/rotate-export-token")
def rotate_planner_export_token(db: Session = Depends(get_db)):
    settings = _get_or_create_settings(db)
    settings.outbound_ics_token = _generate_export_token()
    db.commit()
    db.refresh(settings)
    return _serialize_settings(settings)


def _escape_ics_text(value: Optional[str]) -> str:
    text = str(value or "")
    text = text.replace("\\", "\\\\")
    text = text.replace(";", "\\;").replace(",", "\\,")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.replace("\n", "\\n")


def _build_event_ics_lines(event: models.PlannerEvent, timezone_name: str, default_day_start: str) -> List[str]:
    time_text = _normalize_time(event.time_slot, default_day_start)
    hh, mm = time_text.split(":")
    start_dt = datetime(event.date.year, event.date.month, event.date.day, int(hh), int(mm))
    duration = max(15, int(event.duration_minutes or 30))
    end_dt = start_dt + timedelta(minutes=duration)

    stamp_src = event.updated_at or event.created_at or datetime.utcnow()
    if stamp_src.tzinfo is None:
        stamp_src = stamp_src.replace(tzinfo=timezone.utc)
    dtstamp = stamp_src.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    uid = f"planner-event-{event.id}@reviewdashboard"
    summary = _escape_ics_text(event.title or "Planner Event")

    lines = [
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{dtstamp}",
        f"DTSTART;TZID={timezone_name}:{start_dt.strftime('%Y%m%dT%H%M%S')}",
        f"DTEND;TZID={timezone_name}:{end_dt.strftime('%Y%m%dT%H%M%S')}",
        f"SUMMARY:{summary}",
        f"STATUS:{'CANCELLED' if _normalize_status(event.status) == 'Cancelled' else 'CONFIRMED'}",
    ]

    if event.description:
        lines.append(f"DESCRIPTION:{_escape_ics_text(event.description)}")
    if event.venue:
        lines.append(f"LOCATION:{_escape_ics_text(event.venue)}")

    lines.append("END:VEVENT")
    return lines


@router.get("/export.ics")
def export_planner_ics(
    tenant_id: str,
    token: Optional[str] = None,
    start_date: Optional[DateValue] = None,
    end_date: Optional[DateValue] = None,
):
    # Calendar apps (Apple/Google Calendar) subscribe to this URL directly —
    # they can't send an X-Tenant-ID header or bearer token, so tenant_id is
    # a query param here and the per-org outbound_ics_token stands in for
    # auth, same idea as the Telegram webhook's per-org secret path segment.
    import database
    db = database.open_tenant_session(tenant_id)
    try:
        return _export_planner_ics(db, token, start_date, end_date)
    finally:
        db.close()


def _export_planner_ics(
    db: Session,
    token: Optional[str],
    start_date: Optional[DateValue],
    end_date: Optional[DateValue],
):
    settings = _get_or_create_settings(db)
    expected_token = (settings.outbound_ics_token or "").strip()
    if not expected_token or token != expected_token:
        raise HTTPException(status_code=403, detail="Invalid ICS token")

    start = start_date or (DateValue.today() - timedelta(days=30))
    end = end_date or (DateValue.today() + timedelta(days=365))
    if end < start:
        raise HTTPException(status_code=400, detail="end_date must be on or after start_date")

    rows = db.query(models.PlannerEvent).filter(
        models.PlannerEvent.date >= start,
        models.PlannerEvent.date <= end,
        models.PlannerEvent.status != "Cancelled",
        or_(models.PlannerEvent.source == None, models.PlannerEvent.source != "external_calendar"),
    ).order_by(
        models.PlannerEvent.date,
        models.PlannerEvent.time_slot,
        models.PlannerEvent.created_at
    ).all()

    tz_name = settings.timezone or "Asia/Kolkata"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//ReviewDashboard//Planner//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "REFRESH-INTERVAL;VALUE=DURATION:PT5M",
        "X-PUBLISHED-TTL:PT5M",
        f"X-WR-CALNAME:{_escape_ics_text('Review Dashboard Planner')}",
        f"X-WR-TIMEZONE:{_escape_ics_text(tz_name)}",
    ]

    for event in rows:
        lines.extend(_build_event_ics_lines(event, tz_name, settings.day_start or "10:00"))

    lines.append("END:VCALENDAR")
    content = "\r\n".join(lines) + "\r\n"
    content_etag = hashlib.sha256(content.encode("utf-8")).hexdigest()
    now_http = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")
    return Response(
        content=content,
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": 'inline; filename="reviewdashboard-planner.ics"',
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0, s-maxage=0",
            "Pragma": "no-cache",
            "Expires": "0",
            "ETag": f"\"{content_etag}\"",
            "Last-Modified": now_http,
        },
    )


@router.post("/sync-ics")
def sync_ics_events(data: IcsSyncRequest, db: Session = Depends(get_db)):
    settings = _get_or_create_settings(db)
    ics_url = _normalize_ics_url(data.ics_url or settings.apple_ics_url or "")
    if not ics_url:
        raise HTTPException(status_code=400, detail="Apple ICS URL is not configured")

    start = data.start_date or DateValue.today()
    end = data.end_date or (start + timedelta(days=21))
    if end < start:
        raise HTTPException(status_code=400, detail="end_date must be on or after start_date")

    try:
        raw_ics = _fetch_ics_text(ics_url)
    except HTTPError as exc:
        raise HTTPException(status_code=400, detail=f"ICS fetch failed: HTTP {exc.code}") from exc
    except URLError as exc:
        raise HTTPException(status_code=400, detail=f"ICS fetch failed: {exc.reason}") from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"ICS fetch failed: {str(exc)}") from exc

    incoming = _parse_ics_events(raw_ics, start, end, settings.day_start or "10:00")
    existing = db.query(models.PlannerEvent).filter(
        models.PlannerEvent.source == "external_calendar",
        models.PlannerEvent.date >= start,
        models.PlannerEvent.date <= end
    ).all()
    by_uid = {row.external_uid: row for row in existing if row.external_uid}
    seen_uids = set()
    created = 0
    updated = 0

    for item in incoming:
        uid = item["external_uid"]
        seen_uids.add(uid)
        row = by_uid.get(uid)
        if row:
            row.title = item["title"]
            row.date = item["date"]
            row.time_slot = item["time_slot"]
            row.duration_minutes = item["duration_minutes"]
            row.event_type = item["event_type"]
            row.status = item["status"]
            row.color = item["color"]
            row.description = item["description"]
            row.venue = item["venue"]
            row.attendees = item["attendees"]
            row.external_calendar = item["external_calendar"]
            row.is_locked = True
            updated += 1
            continue

        db.add(models.PlannerEvent(**item))
        created += 1

    deleted = 0
    for row in existing:
        if row.external_uid and row.external_uid not in seen_uids:
            db.delete(row)
            deleted += 1

    if data.ics_url is not None:
        normalized_input = _normalize_ics_url(data.ics_url)
        settings.apple_ics_url = normalized_input or None
    settings.last_ics_sync_at = datetime.utcnow()

    db.commit()
    return {
        "created": created,
        "updated": updated,
        "deleted": deleted,
        "in_range": len(incoming),
        "start_date": str(start),
        "end_date": str(end),
    }


@router.get("/")
def get_events(start_date: Optional[DateValue] = None, end_date: Optional[DateValue] = None, db: Session = Depends(get_db)):
    q = db.query(models.PlannerEvent)
    if start_date:
        q = q.filter(models.PlannerEvent.date >= start_date)
    if end_date:
        q = q.filter(models.PlannerEvent.date <= end_date)
    rows = q.order_by(models.PlannerEvent.date, models.PlannerEvent.time_slot, models.PlannerEvent.created_at).all()

    dept_ids = sorted({row.department_id for row in rows if row.department_id})
    dept_names = {}
    if dept_ids:
        depts = db.query(models.Department).filter(models.Department.id.in_(dept_ids)).all()
        dept_names = {d.id: d.name for d in depts}

    event_ids = [row.id for row in rows]
    draft_rows = []
    if event_ids:
        draft_rows = db.query(models.FieldVisitDraft.id, models.FieldVisitDraft.planner_event_id).filter(
            models.FieldVisitDraft.planner_event_id.in_(event_ids)
        ).all()
    draft_by_event_id = {planner_event_id: draft_id for draft_id, planner_event_id in draft_rows if planner_event_id}

    return [
        _serialize_event(
            row,
            dept_names.get(row.department_id),
            draft_by_event_id.get(row.id),
        )
        for row in rows
    ]


@router.post("/")
def create_event(
    data: EventCreate,
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_current_user_optional),
):
    payload = data.dict()
    payload["event_type"] = _normalize_event_type(payload.get("event_type"))
    payload["status"] = _normalize_status(payload.get("status"))
    payload["time_slot"] = _normalize_time(payload.get("time_slot"), "10:00")
    payload["duration_minutes"] = max(15, int(payload.get("duration_minutes") or 30))

    event = models.PlannerEvent(**payload)
    db.add(event)
    db.flush()
    _sync_department_meeting_from_event(event, db)
    draft_id = _sync_field_visit_draft_from_event(event, db)
    _audit_log(db, current_user, "created", event.id, f"Created planner event: {event.title}")
    db.commit()
    db.refresh(event)

    dept_name = None
    if event.department_id:
        dept = db.query(models.Department).filter(models.Department.id == event.department_id).first()
        dept_name = dept.name if dept else None
    if draft_id is None:
        linked_draft = db.query(models.FieldVisitDraft.id).filter(
            models.FieldVisitDraft.planner_event_id == event.id
        ).first()
        draft_id = linked_draft[0] if linked_draft else None
    return _serialize_event(event, dept_name, draft_id)


@router.put("/{event_id}")
def update_event(
    event_id: int,
    data: EventUpdate,
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_current_user_optional),
):
    event = db.query(models.PlannerEvent).filter(models.PlannerEvent.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    if event.is_locked:
        raise HTTPException(status_code=400, detail="External calendar events are read-only")

    payload = data.dict(exclude_unset=True)
    before = {}
    if current_user:
        for k in payload.keys():
            if hasattr(event, k):
                before[k] = getattr(event, k)
    if "event_type" in payload and payload["event_type"] is not None:
        payload["event_type"] = _normalize_event_type(payload["event_type"])
    if "status" in payload and payload["status"] is not None:
        payload["status"] = _normalize_status(payload["status"])
    if "time_slot" in payload and payload["time_slot"] is not None:
        payload["time_slot"] = _normalize_time(payload["time_slot"], event.time_slot or "10:00")
    if "duration_minutes" in payload and payload["duration_minutes"] is not None:
        payload["duration_minutes"] = max(15, int(payload["duration_minutes"]))

    for k, v in payload.items():
        setattr(event, k, v)

    if (_normalize_event_type(event.event_type) not in {"meeting", "review"} or not event.department_id) and event.department_meeting_id:
        linked_meeting = db.query(models.DepartmentMeeting).filter(
            models.DepartmentMeeting.id == event.department_meeting_id
        ).first()
        if linked_meeting:
            db.delete(linked_meeting)
        event.department_meeting_id = None

    _sync_department_meeting_from_event(event, db)
    draft_id = _sync_field_visit_draft_from_event(event, db)
    if current_user:
        changes = {}
        for k, old in before.items():
            new = getattr(event, k, None)
            if str(old) != str(new):
                changes[k] = {"from": old, "to": new}
        _audit_log(db, current_user, "updated", event.id, f"Updated planner event: {event.title}", changes=changes or None)
    db.commit()
    db.refresh(event)

    dept_name = None
    if event.department_id:
        dept = db.query(models.Department).filter(models.Department.id == event.department_id).first()
        dept_name = dept.name if dept else None
    if draft_id is None:
        linked_draft = db.query(models.FieldVisitDraft.id).filter(
            models.FieldVisitDraft.planner_event_id == event.id
        ).first()
        draft_id = linked_draft[0] if linked_draft else None
    return _serialize_event(event, dept_name, draft_id)


@router.delete("/{event_id}")
def delete_event(
    event_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_current_user_optional),
):
    event = db.query(models.PlannerEvent).filter(models.PlannerEvent.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    if event.is_locked:
        raise HTTPException(status_code=400, detail="External calendar events are read-only")

    if event.department_meeting_id:
        linked = db.query(models.DepartmentMeeting).filter(
            models.DepartmentMeeting.id == event.department_meeting_id
        ).first()
        if linked:
            db.delete(linked)

    linked_field_visit = db.query(models.FieldVisitDraft).filter(
        models.FieldVisitDraft.planner_event_id == event.id
    ).first()
    if linked_field_visit:
        linked_field_visit.planner_event_id = None
        linked_field_visit.status = "Draft"
        linked_field_visit.planned_date = None
        linked_field_visit.planned_time = None

    title = event.title
    db.delete(event)
    _audit_log(db, current_user, "deleted", event_id, f"Deleted planner event: {title}")
    db.commit()
    return {"message": "Deleted"}
