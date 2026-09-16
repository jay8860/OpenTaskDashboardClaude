from fastapi import APIRouter, Depends, HTTPException, Header, Query, UploadFile, File
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, or_, case
from pydantic import BaseModel
from typing import Optional, List
from datetime import date, datetime
import re
import os
import uuid
from pathlib import Path
from io import BytesIO
from PIL import Image
import json

from database import get_db, DATA_DIR
from tenant_auth import get_current_user_optional
import tenant_models as models
import main_models
from gemini_utils import get_current_org, resolve_gemini_key

router = APIRouter()

MAX_TASK_IMAGE_BYTES = int(os.getenv("MAX_TASK_IMAGE_BYTES", str(8 * 1024 * 1024)))
MAX_TASK_ATTACHMENT_BYTES = int(os.getenv("MAX_TASK_ATTACHMENT_BYTES", str(20 * 1024 * 1024)))

# Uploaded task images/attachments are namespaced per tenant under the same
# tree main.py mounts at /uploads, so one org's files never collide with or
# are reachable via another org's tenant_id.
UPLOADS_ROOT = os.path.join(DATA_DIR, "tenant_uploads")


def _safe_tenant(tenant_id: Optional[str]) -> str:
    if not tenant_id:
        raise HTTPException(status_code=400, detail="X-Tenant-ID header is required")
    return os.path.basename(tenant_id)


def _task_upload_dir(tenant_id: str) -> str:
    path = os.path.join(UPLOADS_ROOT, _safe_tenant(tenant_id), "tasks")
    os.makedirs(path, exist_ok=True)
    return path


def _task_attachment_dir(tenant_id: str) -> str:
    path = os.path.join(UPLOADS_ROOT, _safe_tenant(tenant_id), "task-attachments")
    os.makedirs(path, exist_ok=True)
    return path

ATTACHMENT_TYPE_BY_EXT = {
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image", ".gif": "image", ".heic": "image",
    ".pdf": "pdf",
    ".xlsx": "excel", ".xls": "excel", ".csv": "excel",
    ".docx": "word", ".doc": "word",
    ".pptx": "ppt", ".ppt": "ppt",
    ".txt": "other",
}


def _audit_log(
    db: Session,
    actor: models.User,
    action: str,
    target_id: Optional[int],
    summary: str,
    changes: Optional[dict] = None,
) -> None:
    try:
        row = models.AuditLog(
            actor_user_id=actor.id if actor else None,
            actor_username=getattr(actor, "username", None),
            actor_role=getattr(actor, "role", None),
            target_type="task",
            target_id=target_id,
            action=action,
            summary=summary,
            changes_json=(json.dumps(changes) if changes else None),
        )
        db.add(row)
    except Exception:
        # Never break task flow due to audit logging.
        pass


class TaskCreate(BaseModel):
    task_number: Optional[str] = None
    description: Optional[str] = None
    image_url: Optional[str] = None
    assigned_agency: Optional[str] = None
    allocated_date: Optional[date] = None
    time_given: Optional[str] = None
    deadline_date: Optional[date] = None
    completion_date: Optional[str] = None
    status: Optional[str] = "Pending"
    priority: Optional[str] = "Normal"
    is_pinned: Optional[bool] = False
    is_today: Optional[bool] = False
    steno_comment: Optional[str] = None
    steno_last_updated_at: Optional[date] = None
    provisional_complete: Optional[bool] = False
    remarks: Optional[str] = None
    department_id: Optional[int] = None
    assigned_employee_id: Optional[int] = None
    secondary_assigned_employee_id: Optional[int] = None
    # Unlimited assignees (ordered). When provided it overrides the legacy
    # assigned_employee_id / secondary_assigned_employee_id pair.
    assigned_employee_ids: Optional[List[int]] = None
    # Values for the org's custom form_schema fields (see FormBuilder / saas.py).
    data: Optional[dict] = None


class TaskUpdate(BaseModel):
    task_number: Optional[str] = None
    description: Optional[str] = None
    image_url: Optional[str] = None
    assigned_agency: Optional[str] = None
    allocated_date: Optional[date] = None
    time_given: Optional[str] = None
    deadline_date: Optional[date] = None
    completion_date: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    is_pinned: Optional[bool] = None
    is_today: Optional[bool] = None
    steno_comment: Optional[str] = None
    steno_last_updated_at: Optional[date] = None
    provisional_complete: Optional[bool] = None
    remarks: Optional[str] = None
    department_id: Optional[int] = None
    assigned_employee_id: Optional[int] = None
    secondary_assigned_employee_id: Optional[int] = None
    assigned_employee_ids: Optional[List[int]] = None
    data: Optional[dict] = None


class BulkUpdateRequest(BaseModel):
    updates: List[dict]


def _normalize_task_status(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"in progress", "in_progress", "progress"}:
        return "Pending"
    if text in {"completed", "done"}:
        return "Completed"
    if text in {"overdue"}:
        return "Overdue"
    if text in {"pending", ""}:
        return "Pending"
    return "Pending"


def _effective_task_status(task: models.Task, today: Optional[date] = None) -> str:
    today = today or date.today()
    raw_status = (task.status or "").strip().lower()
    completion_text = str(task.completion_date or "").strip()

    if raw_status in {"completed", "done", "closed"} or completion_text:
        return "Completed"
    if task.deadline_date and task.deadline_date < today:
        return "Overdue"
    if raw_status in {"in progress", "in_progress", "progress"}:
        return "Pending"
    return "Pending"


FOLLOW_UP_DAYS = 7


def _is_follow_up_due(task: models.Task, today: Optional[date] = None) -> bool:
    """True once 7+ days have passed since the last dated steno entry, for
    any task that isn't already (effectively) completed."""
    if not task.steno_last_updated_at:
        return False
    today = today or date.today()
    if _effective_task_status(task, today) == "Completed":
        return False
    return (today - task.steno_last_updated_at).days >= FOLLOW_UP_DAYS


def _coerce_date_field(value, field_name: str) -> Optional[date]:
    if value in (None, "", "null", "None"):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value

    text = str(value).strip()
    if not text:
        return None

    # Try common formats first.
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue

    # Fallback for ISO-like datetime strings.
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid {field_name} value: {value}")


def _coerce_int_field(value):
    if value in (None, "", "null", "None"):
        return None
    if isinstance(value, int):
        return value
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"Invalid numeric value: {value}")


def _canonical_text(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text = " ".join(str(value).strip().split())
    return text or None


def _agency_key(value: Optional[str]) -> Optional[str]:
    text = _canonical_text(value)
    if not text:
        return None
    key = re.sub(r"[^a-z0-9]+", "", text.casefold())
    return key or text.casefold()


def _effective_agency_expr():
    return func.coalesce(
        func.nullif(func.trim(models.Task.assigned_agency), ""),
        func.nullif(func.trim(models.Employee.display_username), ""),
        func.nullif(func.trim(models.Employee.name), ""),
        "Unassigned",
    )


def _effective_agency_value(task: models.Task) -> str:
    if task.assigned_agency and task.assigned_agency.strip():
        return _canonical_text(task.assigned_agency) or "Unassigned"
    if task.assigned_employee:
        if task.assigned_employee.display_username and task.assigned_employee.display_username.strip():
            return _canonical_text(task.assigned_employee.display_username) or "Unassigned"
        if task.assigned_employee.name and task.assigned_employee.name.strip():
            return _canonical_text(task.assigned_employee.name) or "Unassigned"
    return "Unassigned"


def _dedupe_employee_ids(ids) -> List[int]:
    """Coerce to ints, drop None/invalid, dedupe preserving order."""
    seen = set()
    out: List[int] = []
    for raw in ids or []:
        try:
            value = int(raw)
        except (TypeError, ValueError):
            continue
        if value in seen:
            continue
        seen.add(value)
        out.append(value)
    return out


def _sync_assignees(db: Session, task: models.Task, employee_ids) -> None:
    """Replace task_assignees rows (positions 0..n-1) and keep the legacy
    assigned_employee_id / secondary_assigned_employee_id columns consistent."""
    ids = _dedupe_employee_ids(employee_ids)
    db.query(models.TaskAssignee).filter(models.TaskAssignee.task_id == task.id).delete(synchronize_session=False)
    for pos, emp_id in enumerate(ids):
        db.add(models.TaskAssignee(task_id=task.id, employee_id=emp_id, position=pos))
    task.assigned_employee_id = ids[0] if ids else None
    task.secondary_assigned_employee_id = ids[1] if len(ids) > 1 else None
    try:
        db.expire(task, ["assignee_links"])
    except Exception:
        pass


def _legacy_assignee_ids(task: models.Task) -> List[int]:
    return _dedupe_employee_ids([task.assigned_employee_id, task.secondary_assigned_employee_id])


def _pick_group_label(task: models.Task, group_key: str) -> tuple[str, int]:
    emp = task.assigned_employee
    if emp and emp.display_username:
        label = _canonical_text(emp.display_username)
        if label and _agency_key(label) == group_key:
            return label, 0
    if task.assigned_agency:
        label = _canonical_text(task.assigned_agency)
        if label and _agency_key(label) == group_key:
            return label, 1
    if emp and emp.name:
        label = _canonical_text(emp.name)
        if label and _agency_key(label) == group_key:
            return label, 2
    return "Unassigned", 3


def _aggregate_agencies(tasks: List[models.Task], include_unassigned: bool = True) -> List[dict]:
    unassigned_key = _agency_key("Unassigned")
    grouped = {}

    def _bump(effective_value: str, task: models.Task):
        key = _agency_key(effective_value) or unassigned_key
        label, priority = _pick_group_label(task, key)
        if label == "Unassigned" and key != unassigned_key:
            # Person is not this task's primary assignee/agency; use the
            # effective value itself as the label.
            label, priority = effective_value, 2
        row = grouped.get(key)
        if not row:
            grouped[key] = {"agency": label, "count": 1, "_priority": priority}
            return
        row["count"] += 1
        if priority < row["_priority"]:
            row["agency"] = label
            row["_priority"] = priority

    def _employee_effective(emp) -> Optional[str]:
        if not emp:
            return None
        return _canonical_text(emp.display_username) or _canonical_text(emp.name)

    for task in tasks:
        # Count the task once per distinct person/agency (dedupe by key so a
        # person present both in assignee_links and legacy fields counts once).
        seen_keys = set()

        def _bump_once(effective_value: Optional[str]):
            eff = effective_value or "Unassigned"
            key = _agency_key(eff) or unassigned_key
            if key in seen_keys:
                return
            seen_keys.add(key)
            _bump(eff, task)

        _bump_once(_effective_agency_value(task))
        if task.secondary_assigned_employee:
            _bump_once(_employee_effective(task.secondary_assigned_employee) or "Unassigned")
        for link in (task.assignee_links or []):
            eff = _employee_effective(getattr(link, "employee", None))
            if eff:
                _bump_once(eff)

    rows = []
    for key, row in grouped.items():
        if not include_unassigned and key == unassigned_key:
            continue
        rows.append({"agency": row["agency"], "count": row["count"]})
    rows.sort(key=lambda item: item["agency"].casefold())
    return rows


def generate_task_number(db: Session, assigned_agency: Optional[str], department_id: Optional[int]) -> str:
    prefix = "TSK"
    if assigned_agency:
        letters = re.sub(r'[^A-Za-z]', '', assigned_agency)
        if len(letters) >= 3:
            prefix = letters[:3].upper()
        elif len(letters) > 0:
            prefix = letters.upper().ljust(3, 'X')
    elif department_id:
        dept = db.query(models.Department).filter(models.Department.id == department_id).first()
        if dept:
            short = dept.short_name or dept.name
            letters = re.sub(r'[^A-Za-z]', '', short)
            if len(letters) >= 3:
                prefix = letters[:3].upper()

    existing = db.query(models.Task).filter(
        models.Task.task_number.like(f"{prefix}-%")
    ).all()
    used_nums = set()
    for t in existing:
        m = re.match(rf'^{re.escape(prefix)}-(\d+)$', t.task_number or '')
        if m:
            used_nums.add(int(m.group(1)))
    seq = 1
    while seq in used_nums and seq <= 999:
        seq += 1
    return f"{prefix}-{str(seq).zfill(3)}"


def task_to_dict(t: models.Task) -> dict:
    assignees = []
    for link in (t.assignee_links or []):
        emp = link.employee
        if not emp:
            continue
        assignees.append({
            "id": emp.id,
            "name": emp.name,
            "display_username": emp.display_username,
        })
    if not assignees:
        # Legacy tasks without task_assignees rows: fall back to the
        # primary/secondary relationships.
        for emp in (t.assigned_employee, t.secondary_assigned_employee):
            if emp and all(a["id"] != emp.id for a in assignees):
                assignees.append({
                    "id": emp.id,
                    "name": emp.name,
                    "display_username": emp.display_username,
                })
    return {
        "assignees": assignees,
        "attachments": [attachment_to_dict(a) for a in (t.attachments or [])],
        "id": t.id,
        "task_number": t.task_number,
        "description": t.description,
        "image_url": t.image_url,
        "assigned_agency": t.assigned_agency,
        "allocated_date": str(t.allocated_date) if t.allocated_date else None,
        "time_given": t.time_given,
        "deadline_date": str(t.deadline_date) if t.deadline_date else None,
        "completion_date": t.completion_date,
        "status": _effective_task_status(t),
        "priority": t.priority,
        "is_pinned": t.is_pinned or False,
        "is_today": t.is_today or False,
        "steno_comment": t.steno_comment,
        "steno_last_updated_at": str(t.steno_last_updated_at) if t.steno_last_updated_at else None,
        "follow_up_due": _is_follow_up_due(t),
        "provisional_complete": t.provisional_complete or False,
        "remarks": t.remarks,
        "department_id": t.department_id,
        "source": t.source,
        "data": t.data or {},
        "assigned_employee_id": t.assigned_employee_id,
        "secondary_assigned_employee_id": t.secondary_assigned_employee_id,
        "assigned_employee_name": t.assigned_employee.name if t.assigned_employee else None,
        "assigned_employee_display_username": t.assigned_employee.display_username if t.assigned_employee else None,
        "secondary_assigned_employee_name": t.secondary_assigned_employee.name if t.secondary_assigned_employee else None,
        "secondary_assigned_employee_display_username": t.secondary_assigned_employee.display_username if t.secondary_assigned_employee else None,
        "created_at": str(t.created_at)
    }


def _store_task_image(tenant_id: str, task_id: int, upload: UploadFile) -> str:
    filename = (upload.filename or "").strip()
    ext = Path(filename).suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise HTTPException(status_code=400, detail="Unsupported image format. Use PNG/JPG/WEBP.")

    stored_name = f"task_{task_id}_{uuid.uuid4().hex}.png"
    out_path = os.path.join(_task_upload_dir(tenant_id), stored_name)

    total = 0
    try:
        raw = upload.file.read()
        total = len(raw or b"")
        if total > MAX_TASK_IMAGE_BYTES:
            raise HTTPException(status_code=413, detail="Image too large.")
    finally:
        try:
            upload.file.close()
        except Exception:
            pass

    try:
        with Image.open(BytesIO(raw)) as im:
            im = im.convert("RGB")
            max_w = 1400
            max_h = 1400
            im.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
            im.save(out_path, format="PNG", optimize=True)
    except HTTPException:
        raise
    except Exception as exc:
        try:
            if os.path.exists(out_path):
                os.remove(out_path)
        except Exception:
            pass
        raise HTTPException(status_code=400, detail=f"Invalid image: {exc}")

    return f"/uploads/{_safe_tenant(tenant_id)}/tasks/{stored_name}"


@router.post("/{task_id}/image")
def upload_task_image(
    task_id: int, image: UploadFile = File(...),
    tenant_id: str = Header(None, alias="X-Tenant-ID"),
    db: Session = Depends(get_db),
):
    task = db.query(models.Task).filter(models.Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    url = _store_task_image(tenant_id, task_id, image)
    task.image_url = url
    db.commit()
    db.refresh(task)
    return task_to_dict(task)


def attachment_to_dict(a: models.TaskAttachment) -> dict:
    return {
        "id": a.id,
        "task_id": a.task_id,
        "file_url": a.file_url,
        "original_filename": a.original_filename,
        "file_type": a.file_type,
        "file_extension": a.file_extension,
        "file_size": a.file_size,
        "uploaded_at": str(a.uploaded_at) if a.uploaded_at else None,
    }


def _store_task_attachment(tenant_id: str, task_id: int, upload: UploadFile) -> models.TaskAttachment:
    filename = (upload.filename or "").strip()
    ext = Path(filename).suffix.lower()
    file_type = ATTACHMENT_TYPE_BY_EXT.get(ext)
    if not file_type:
        supported = ", ".join(sorted(ATTACHMENT_TYPE_BY_EXT))
        raise HTTPException(status_code=400, detail=f"Unsupported file format: {ext or 'unknown'}. Supported: {supported}")

    stored_name = f"task_{task_id}_{uuid.uuid4().hex}{ext}"
    out_path = os.path.join(_task_attachment_dir(tenant_id), stored_name)

    total = 0
    try:
        with open(out_path, "wb") as out:
            while True:
                chunk = upload.file.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_TASK_ATTACHMENT_BYTES:
                    out.close()
                    if os.path.exists(out_path):
                        os.remove(out_path)
                    raise HTTPException(
                        status_code=413,
                        detail=f"File too large. Max allowed: {MAX_TASK_ATTACHMENT_BYTES // (1024 * 1024)} MB",
                    )
                out.write(chunk)
    finally:
        try:
            upload.file.close()
        except Exception:
            pass

    return models.TaskAttachment(
        task_id=task_id,
        file_url=f"/uploads/{_safe_tenant(tenant_id)}/task-attachments/{stored_name}",
        original_filename=filename or stored_name,
        file_type=file_type,
        file_extension=ext,
        file_size=total,
    )


@router.get("/{task_id}/attachments")
def list_task_attachments(task_id: int, db: Session = Depends(get_db)):
    task = db.query(models.Task).filter(models.Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return [attachment_to_dict(a) for a in (task.attachments or [])]


@router.post("/{task_id}/attachments")
def upload_task_attachments(
    task_id: int,
    files: List[UploadFile] = File(...),
    tenant_id: str = Header(None, alias="X-Tenant-ID"),
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_current_user_optional),
):
    task = db.query(models.Task).filter(models.Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    valid_files = [f for f in files if (f.filename or "").strip()]
    if not valid_files:
        raise HTTPException(status_code=400, detail="At least one valid file is required")

    created: List[models.TaskAttachment] = []
    try:
        for upload in valid_files:
            attachment = _store_task_attachment(tenant_id, task_id, upload)
            db.add(attachment)
            created.append(attachment)
        db.commit()
    except HTTPException:
        db.rollback()
        for attachment in created:
            try:
                path = os.path.join(_task_attachment_dir(tenant_id), os.path.basename(attachment.file_url))
                if os.path.exists(path):
                    os.remove(path)
            except Exception:
                pass
        raise

    for attachment in created:
        db.refresh(attachment)

    if current_user:
        names = ", ".join(a.original_filename or "file" for a in created)
        _audit_log(db, current_user, "updated", task_id, f"Uploaded {len(created)} attachment(s) to task {task.task_number}: {names}")
        db.commit()

    db.refresh(task)
    return task_to_dict(task)


@router.delete("/attachments/{attachment_id}")
def delete_task_attachment(
    attachment_id: int,
    tenant_id: str = Header(None, alias="X-Tenant-ID"),
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_current_user_optional),
):
    attachment = db.query(models.TaskAttachment).filter(models.TaskAttachment.id == attachment_id).first()
    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found")

    task_id = attachment.task_id
    filename = attachment.original_filename
    try:
        path = os.path.join(_task_attachment_dir(tenant_id), os.path.basename(attachment.file_url))
        if os.path.exists(path):
            os.remove(path)
    except Exception:
        pass

    db.delete(attachment)
    db.commit()

    if current_user:
        task = db.query(models.Task).filter(models.Task.id == task_id).first()
        tn = task.task_number if task else task_id
        _audit_log(db, current_user, "updated", task_id, f"Removed attachment '{filename}' from task {tn}")
        db.commit()

    task = db.query(models.Task).filter(models.Task.id == task_id).first()
    return task_to_dict(task) if task else {"message": "Deleted"}


def _sync_task_statuses(db: Session) -> None:
    today = date.today()
    changed = False

    in_progress_count = db.query(models.Task).filter(
        models.Task.status == "In Progress"
    ).update({"status": "Pending"}, synchronize_session=False)
    if in_progress_count:
        changed = True

    pending_to_overdue = db.query(models.Task).filter(
        models.Task.deadline_date < today,
        models.Task.status == "Pending",
        models.Task.completion_date == None
    ).update({"status": "Overdue"}, synchronize_session=False)
    if pending_to_overdue:
        changed = True

    overdue_to_pending = db.query(models.Task).filter(
        models.Task.status == "Overdue",
        models.Task.completion_date == None,
        or_(models.Task.deadline_date == None, models.Task.deadline_date >= today)
    ).update({"status": "Pending"}, synchronize_session=False)
    if overdue_to_pending:
        changed = True

    if changed:
        db.commit()


@router.get("/")
def get_tasks(
    department_id: Optional[int] = None,
    agency: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    is_today: Optional[bool] = None,
    is_pinned: Optional[bool] = None,
    has_attachments: Optional[bool] = None,
    search: Optional[str] = None,
    sort_by: Optional[str] = "deadline_date",
    sort_dir: Optional[str] = "asc",
    db: Session = Depends(get_db)
):
    agency_expr = _effective_agency_expr()
    q = (
        db.query(models.Task)
        .outerjoin(models.Employee, models.Task.assigned_employee_id == models.Employee.id)
        .options(joinedload(models.Task.assigned_employee))
        .options(joinedload(models.Task.secondary_assigned_employee))
        .options(joinedload(models.Task.assignee_links).joinedload(models.TaskAssignee.employee))
        .options(joinedload(models.Task.attachments))
    )
    if department_id:
        q = q.filter(models.Task.department_id == department_id)
    selected_agency_key = _agency_key(agency) if agency else None
    requested_statuses = set()
    if status:
        raw_statuses = [s.strip() for s in status.split(',') if s.strip()]
        requested_statuses = {_normalize_task_status(s) for s in raw_statuses}
        requested_statuses.discard(None)
    if priority:
        q = q.filter(models.Task.priority == priority)
    if is_today is not None:
        q = q.filter(models.Task.is_today == is_today)
    if is_pinned is not None:
        q = q.filter(models.Task.is_pinned == is_pinned)
    if has_attachments is True:
        q = q.filter(models.Task.attachments.any())
    elif has_attachments is False:
        q = q.filter(~models.Task.attachments.any())
    if search:
        search_term = _canonical_text(search) or search
        # Tasks where ANY assignee (via task_assignees) matches the term.
        assignee_match_subq = (
            db.query(models.TaskAssignee.task_id)
            .join(models.Employee, models.TaskAssignee.employee_id == models.Employee.id)
            .filter(or_(
                models.Employee.name.ilike(f"%{search_term}%"),
                models.Employee.display_username.ilike(f"%{search_term}%"),
            ))
        )
        q = q.filter(or_(
            models.Task.task_number.ilike(f"%{search_term}%"),
            models.Task.description.ilike(f"%{search_term}%"),
            models.Task.assigned_agency.ilike(f"%{search_term}%"),
            models.Task.steno_comment.ilike(f"%{search_term}%"),
            models.Employee.name.ilike(f"%{search_term}%"),
            models.Employee.display_username.ilike(f"%{search_term}%"),
            agency_expr.ilike(f"%{search_term}%"),
            models.Task.id.in_(assignee_match_subq),
        ))

    direction = (sort_dir or "asc").strip().lower()
    is_desc = direction == "desc"

    if sort_by == "priority":
        priority_order = case(
            (models.Task.priority == "Critical", 0),
            (models.Task.priority == "High", 1),
            (models.Task.priority == "Normal", 2),
            (models.Task.priority == "Low", 3),
            else_=4
        )
        q = q.order_by(priority_order.desc() if is_desc else priority_order.asc())
    elif sort_by == "task_number":
        q = q.order_by(models.Task.task_number.desc().nullslast() if is_desc else models.Task.task_number.asc().nullslast())
    elif sort_by == "description":
        q = q.order_by(models.Task.description.desc().nullslast() if is_desc else models.Task.description.asc().nullslast())
    elif sort_by == "assigned_agency":
        q = q.order_by(agency_expr.desc() if is_desc else agency_expr.asc())
    elif sort_by == "allocated_date":
        q = q.order_by(models.Task.allocated_date.desc().nullslast() if is_desc else models.Task.allocated_date.asc().nullslast())
    elif sort_by == "created_at":
        q = q.order_by(models.Task.created_at.desc() if is_desc else models.Task.created_at.asc())
    else:  # deadline_date
        q = q.order_by(models.Task.deadline_date.desc().nullslast() if is_desc else models.Task.deadline_date.asc().nullslast())

    tasks = q.all()
    if requested_statuses:
        today = date.today()
        tasks = [task for task in tasks if _effective_task_status(task, today) in requested_statuses]
    if selected_agency_key:
        filtered = []
        for task in tasks:
            keys = {_agency_key(_effective_agency_value(task))}
            if task.secondary_assigned_employee:
                secondary_label = _canonical_text(task.secondary_assigned_employee.display_username) or _canonical_text(task.secondary_assigned_employee.name)
                keys.add(_agency_key(secondary_label))
            for link in (task.assignee_links or []):
                emp = link.employee
                if not emp:
                    continue
                link_label = _canonical_text(emp.display_username) or _canonical_text(emp.name)
                keys.add(_agency_key(link_label))
            keys.discard(None)
            if selected_agency_key in keys:
                filtered.append(task)
        tasks = filtered

    return [task_to_dict(t) for t in tasks]


@router.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    agency_tasks = (
        db.query(models.Task)
        .options(joinedload(models.Task.assigned_employee))
        .options(joinedload(models.Task.secondary_assigned_employee))
        .options(joinedload(models.Task.assignee_links).joinedload(models.TaskAssignee.employee))
        .all()
    )
    today = date.today()
    total = len(agency_tasks)
    completed = 0
    pending = 0
    overdue = 0
    important = 0
    for task in agency_tasks:
        bucket = _effective_task_status(task, today)
        if bucket == "Completed":
            completed += 1
        elif bucket == "Overdue":
            overdue += 1
            pending += 1
        else:
            pending += 1
        if bucket != "Completed" and task.priority in ["High", "Critical"]:
            important += 1
    by_agency = _aggregate_agencies(agency_tasks, include_unassigned=True)
    return {
        "total": total, "completed": completed, "pending": pending,
        "overdue": overdue, "important": important,
        "by_agency": by_agency,
    }


@router.get("/agencies")
def get_agencies(db: Session = Depends(get_db)):
    tasks = (
        db.query(models.Task)
        .options(joinedload(models.Task.assigned_employee))
        .options(joinedload(models.Task.secondary_assigned_employee))
        .options(joinedload(models.Task.assignee_links).joinedload(models.TaskAssignee.employee))
        .all()
    )
    rows = _aggregate_agencies(tasks, include_unassigned=False)
    return [item["agency"] for item in rows]


@router.post("/")
def create_task(
    data: TaskCreate,
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_current_user_optional),
):
    task_data = data.dict()
    requested_assignee_ids = task_data.pop("assigned_employee_ids", None)
    task_data["status"] = _normalize_task_status(task_data.get("status"))
    if not task_data.get("task_number"):
        task_data["task_number"] = generate_task_number(db, task_data.get("assigned_agency"), task_data.get("department_id"))
    if not task_data.get("allocated_date"):
        task_data["allocated_date"] = date.today()
    if task_data.get("completion_date"):
        task_data["status"] = "Completed"
    task = models.Task(**task_data)
    db.add(task)
    db.flush()
    if requested_assignee_ids is not None:
        _sync_assignees(db, task, requested_assignee_ids)
    else:
        legacy_ids = _legacy_assignee_ids(task)
        if legacy_ids:
            _sync_assignees(db, task, legacy_ids)
    db.commit()
    db.refresh(task)
    if current_user:
        _audit_log(db, current_user, "created", task.id, f"Created task {task.task_number}")
        db.commit()
    return task_to_dict(task)


@router.put("/bulk/update")
def bulk_update(data: BulkUpdateRequest, db: Session = Depends(get_db)):
    updated = []
    try:
        for item in data.updates:
            task_id = item.get("id")
            task = db.query(models.Task).filter(models.Task.id == task_id).first()
            if not task:
                continue

            for k, v in item.items():
                if k == "id" or not hasattr(task, k):
                    continue

                if k == "status":
                    v = _normalize_task_status(v)
                elif k in {"allocated_date", "deadline_date", "steno_last_updated_at"}:
                    v = _coerce_date_field(v, k)
                elif k == "completion_date":
                    # completion_date is stored as string in this schema.
                    parsed = _coerce_date_field(v, k)
                    v = parsed.isoformat() if parsed else None
                elif k in {"department_id", "assigned_employee_id", "secondary_assigned_employee_id"}:
                    v = _coerce_int_field(v)

                setattr(task, k, v)

            # Keep completion and status consistent.
            if item.get("completion_date") not in (None, "", "null", "None"):
                task.status = "Completed"
                task.provisional_complete = False
            elif item.get("status") in {"Pending", "Overdue"}:
                task.completion_date = None

            # Keep task_assignees in sync when legacy assignee fields change.
            if ("assigned_employee_id" in item) or ("secondary_assigned_employee_id" in item):
                _sync_assignees(db, task, _legacy_assignee_ids(task))

            updated.append(task_id)

        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Bulk update failed: {exc}")

    return {"updated": updated}


@router.put("/{task_id}")
def update_task(
    task_id: int,
    data: TaskUpdate,
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_current_user_optional),
):
    task = db.query(models.Task).filter(models.Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    payload = data.dict(exclude_unset=True)
    requested_assignee_ids = payload.pop("assigned_employee_ids", None)
    if "status" in payload:
        payload["status"] = _normalize_task_status(payload.get("status"))

    if "completion_date" in payload:
        if payload["completion_date"] in ("", None):
            payload["completion_date"] = None

    before = {}
    if current_user:
        for k in payload.keys():
            if hasattr(task, k):
                before[k] = getattr(task, k)
    for k, v in payload.items():
        if k == "secondary_assigned_employee_id" and v == payload.get("assigned_employee_id"):
            v = None
        setattr(task, k, v)

    # Keep task_assignees in sync with whichever representation was sent.
    if requested_assignee_ids is not None:
        _sync_assignees(db, task, requested_assignee_ids)
    elif ("assigned_employee_id" in payload) or ("secondary_assigned_employee_id" in payload):
        _sync_assignees(db, task, _legacy_assignee_ids(task))

    # Keep completion_date and status consistent in both directions.
    if payload.get("status") == "Completed":
        if not task.completion_date:
            task.completion_date = str(date.today())
        task.provisional_complete = False
    elif "status" in payload and payload.get("status") in {"Pending", "Overdue"}:
        task.completion_date = None
    elif "completion_date" in payload and payload.get("completion_date") is None and task.status == "Completed":
        task.status = "Pending"

    db.commit()
    db.refresh(task)
    if current_user:
        changes = {}
        for k, old in before.items():
            new = getattr(task, k, None)
            if str(old) != str(new):
                changes[k] = {"from": old, "to": new}
        action = "completed" if payload.get("status") == "Completed" else "updated"
        _audit_log(db, current_user, action, task.id, f"Updated task {task.task_number}", changes=changes or None)
        db.commit()
    return task_to_dict(task)


@router.delete("/{task_id}")
def delete_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[models.User] = Depends(get_current_user_optional),
):
    task = db.query(models.Task).filter(models.Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    tn = task.task_number
    db.delete(task)
    db.commit()
    if current_user:
        _audit_log(db, current_user, "deleted", task_id, f"Deleted task {tn}")
        db.commit()
    return {"message": "Deleted"}


@router.get("/executive-summary")
def get_executive_summary(
    db: Session = Depends(get_db),
    org: main_models.Organization = Depends(get_current_org),
):
    """Gemini-generated pointwise summary of this org's active tasks, using
    this org's own Gemini key (Settings -> Integrations) if it set one,
    falling back to the platform default key otherwise.

    Calls the Gemini REST endpoint directly (api_key passed per-request in
    the URL) rather than the google.generativeai SDK, whose genai.configure()
    sets a process-wide key — unsafe here since concurrent requests from
    different tenants must never share or race on each other's API key."""
    import requests as _requests

    api_key = resolve_gemini_key(org)
    if not api_key:
        raise HTTPException(
            status_code=400,
            detail="No Gemini API key configured. Add one under Settings → Integrations.",
        )

    active_tasks = db.query(models.Task).filter(models.Task.status.in_(["Pending", "Overdue"])).all()
    if not active_tasks:
        return {"summary": "No active tasks found."}

    simplified_tasks = []
    for t in active_tasks:
        simplified_tasks.append({
            "task": t.task_number,
            "assigned": t.assigned_agency or (t.assigned_employee.display_username if t.assigned_employee else "Unassigned"),
            "notes": (t.description[:300] + "...") if t.description and len(t.description) > 300 else t.description,
            "status": _effective_task_status(t),
            "deadline": str(t.deadline_date) if t.deadline_date else "No Deadline",
        })

    prompt = f"""
    You are an Executive Assistant. Here is a list of active tasks from the Dashboard.

    TASK LIST:
    {json.dumps(simplified_tasks)}

    INSTRUCTION:
    Create a POINT-WISE Executive Summary for high-level review.
    - Use the EXACT section headers: ### PROGRESS ###, ### INTERVENTION NEEDED ###, and ### OFFICER HIGHLIGHTS ###.
    - DO NOT use excessive bolding (**). Only bold the Task Names.
    - For any task that is "Overdue", append the tag [OVERDUE] in the text.
    - Format:
      * Task Name: Summary of progress or bottleneck. [Status Tag if Overdue]

    SECTIONS:
    ### PROGRESS ###: Mention tasks where there are notes indicating progress.
    ### INTERVENTION NEEDED ###: Highlight tasks that are stuck or [OVERDUE].
    ### OFFICER HIGHLIGHTS ###: Briefly mention workload highlights.

    Keep it clean, professional, and concise. Use a simple bulleted list.
    """

    try:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.0-flash:generateContent?key={api_key}"
        )
        resp = _requests.post(
            url,
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=60,
        )
        resp.raise_for_status()
        parsed = resp.json()
        parts = parsed["candidates"][0]["content"]["parts"]
        text = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        if not text:
            raise RuntimeError("Gemini returned an empty response.")
        return {"summary": text}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gemini Summary Error: {str(e)}")
