from collections import defaultdict
from datetime import date, datetime
from typing import Optional
import re

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, joinedload

import tenant_models as models
from database import get_db
from routers.departments import get_departments, get_department_meetings_overview
from routers.reviews import get_sessions
from routers.tasks import get_stats, get_tasks
# NOTE: field_visits and planner routers aren't ported yet (see repo README),
# so the /dashboard rollup below omits plannerRows/fieldVisitDraftRows for now.

router = APIRouter()


def _parse_date_maybe(value: Optional[str]) -> Optional[date]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None

    # Accept common date formats from migrated data
    for fmt in (
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%d-%m-%y",
        "%d/%m/%y",
    ):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except Exception:
            continue
    return None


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


def _effective_agency(task: models.Task) -> str:
    if task.assigned_agency and task.assigned_agency.strip():
        return _canonical_text(task.assigned_agency) or "Unassigned"
    if task.assigned_employee:
        if task.assigned_employee.display_username and task.assigned_employee.display_username.strip():
            return _canonical_text(task.assigned_employee.display_username) or "Unassigned"
        if task.assigned_employee.name and task.assigned_employee.name.strip():
            return _canonical_text(task.assigned_employee.name) or "Unassigned"
    return "Unassigned"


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


def _task_bucket(task: models.Task, today: date) -> str:
    raw_status = (task.status or "").strip().lower()
    completion_text = (task.completion_date or "").strip()

    if raw_status in {"completed", "done", "closed"} or completion_text:
        return "Completed"

    if raw_status == "overdue":
        return "Overdue"

    if task.deadline_date and task.deadline_date < today:
        return "Overdue"

    if raw_status in {"in progress", "in_progress", "progress"}:
        return "In Progress"

    return "Pending"


@router.get("/tasks")
def get_task_analytics(db: Session = Depends(get_db)):
    today = date.today()
    tasks = (
        db.query(models.Task)
        .options(joinedload(models.Task.assigned_employee))
        .all()
    )

    summary = {"total": 0, "completed": 0, "pending": 0, "in_progress": 0, "overdue": 0}
    bottlenecks = defaultdict(int)
    workload = defaultdict(int)
    oldest_pending = []
    agency_labels = {}
    agency_label_priority = {}

    agency_perf = defaultdict(lambda: {
        "agency": "",
        "total": 0,
        "completed": 0,
        "pending": 0,
        "in_progress": 0,
        "overdue": 0,
        "speed_sum": 0,
        "speed_count": 0,
    })

    for task in tasks:
        bucket = _task_bucket(task, today)
        agency = _effective_agency(task)
        agency_group_key = _agency_key(agency) or "unassigned"
        label, label_priority = _pick_group_label(task, agency_group_key)

        if (
            agency_group_key not in agency_label_priority
            or label_priority < agency_label_priority[agency_group_key]
        ):
            agency_label_priority[agency_group_key] = label_priority
            agency_labels[agency_group_key] = label

        agency_label = agency_labels.get(agency_group_key, agency)

        summary["total"] += 1
        if bucket == "Completed":
            summary["completed"] += 1
        elif bucket == "Overdue":
            summary["overdue"] += 1
        elif bucket == "In Progress":
            summary["in_progress"] += 1
        else:
            summary["pending"] += 1

        perf = agency_perf[agency_group_key]
        perf["agency"] = agency_label
        perf["total"] += 1
        if bucket == "Completed":
            perf["completed"] += 1
        elif bucket == "Overdue":
            perf["overdue"] += 1
        elif bucket == "In Progress":
            perf["in_progress"] += 1
        else:
            perf["pending"] += 1

        if bucket == "Overdue":
            bottlenecks[agency_group_key] += 1

        if bucket in {"Pending", "In Progress", "Overdue"}:
            workload[agency_group_key] += 1

            start_date = task.allocated_date or (task.created_at.date() if task.created_at else today)
            days_open = max((today - start_date).days, 0)
            oldest_pending.append({
                "id": task.id,
                "task_number": task.task_number,
                "description": task.description or "No description",
                "agency": agency_label,
                "status": bucket,
                "days_open": days_open,
                "deadline_date": str(task.deadline_date) if task.deadline_date else None,
            })

        if bucket == "Completed":
            start_date = task.allocated_date or (task.created_at.date() if task.created_at else None)
            completion_date = _parse_date_maybe(task.completion_date)
            if not completion_date and task.updated_at:
                completion_date = task.updated_at.date()
            if start_date and completion_date and completion_date >= start_date:
                perf["speed_sum"] += (completion_date - start_date).days
                perf["speed_count"] += 1

    health = [
        {"name": "Completed", "value": summary["completed"], "color": "#10b981", "status_filter": "Completed"},
        {"name": "Overdue", "value": summary["overdue"], "color": "#ef4444", "status_filter": "Overdue"},
        {"name": "Pending", "value": summary["pending"], "color": "#f59e0b", "status_filter": "Pending"},
        {"name": "In Progress", "value": summary["in_progress"], "color": "#6366f1", "status_filter": "In Progress"},
    ]

    critical_bottlenecks = [
        {"agency": agency_labels.get(agency_key, "Unassigned"), "count": count}
        for agency_key, count in sorted(
            bottlenecks.items(),
            key=lambda x: (-x[1], agency_labels.get(x[0], "Unassigned").casefold())
        )[:10]
    ]

    highest_workload = [
        {"agency": agency_labels.get(agency_key, "Unassigned"), "count": count}
        for agency_key, count in sorted(
            workload.items(),
            key=lambda x: (-x[1], agency_labels.get(x[0], "Unassigned").casefold())
        )[:10]
    ]

    oldest_pending = sorted(oldest_pending, key=lambda x: (-x["days_open"], x["id"]))[:10]

    agency_performance = []
    for row in agency_perf.values():
        avg_speed = None
        if row["speed_count"] > 0:
            avg_speed = round(row["speed_sum"] / row["speed_count"], 1)
        agency_performance.append({
            "agency": row["agency"],
            "total": row["total"],
            "completed": row["completed"],
            "pending": row["pending"],
            "in_progress": row["in_progress"],
            "overdue": row["overdue"],
            "avg_speed_days": avg_speed,
        })

    agency_performance.sort(key=lambda x: (-x["overdue"], -x["pending"], -x["total"], x["agency"].casefold()))

    return {
        "summary": summary,
        "health": health,
        "critical_bottlenecks": critical_bottlenecks,
        "highest_workload": highest_workload,
        "oldest_pending": oldest_pending,
        "agency_performance": agency_performance,
        "generated_at": datetime.utcnow().isoformat() + "Z",
    }


@router.get("/dashboard")
def get_dashboard_overview(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    db: Session = Depends(get_db),
):
    return {
        "departments": get_departments(db=db),
        "taskStats": get_stats(db=db),
        "taskRows": get_tasks(status="Pending,In Progress,Overdue", db=db),
        "reviewRows": get_sessions(db=db),
        "deptMeetings": get_department_meetings_overview(db=db),
        # plannerRows / fieldVisitDraftRows omitted: planner and field-visits
        # routers aren't ported yet (see repo README).
    }
