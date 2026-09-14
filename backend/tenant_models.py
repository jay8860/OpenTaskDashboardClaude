"""
Per-tenant database schema. Every table here lives in its own SQLite file
(backend/data/tenants/tenant_<id>.db) — see database.py:get_tenant_engine —
so one organization's rows never share a table with another's. There is no
tenant_id column anywhere in this file because there doesn't need to be one:
isolation comes from each org getting a separate database file, not from a
shared table filtered by tenant.

This is a merge of two codebases:
  - OpenTaskDashboardClaude's original Task/Employee (Google-Sheets-sync
    oriented: task_number, data JSON, scheduled_date, attachment_data)
  - ReviewDashboard's fuller governance schema (Departments, Reviews,
    Employees with department links, Todos, audit log, document AI
    attachments, planner, field visits)

Local single-tenant auth (models.User in ReviewDashboard) is intentionally
NOT part of this file — user identity is global now (see main_models.py:
GlobalUser + Membership), not per-tenant. `User` below is an alias to the
request-scoped CurrentUser used only so ported ReviewDashboard route code
that type-hints `models.User` keeps working unmodified.
"""
from sqlalchemy import (
    Column, Integer, String, Text, Date, DateTime, ForeignKey, Boolean,
    Float, JSON, UniqueConstraint, inspect, text,
)
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base
import datetime
import re

from tenant_auth import CurrentUser as User  # noqa: F401  (compat alias, see module docstring)


# ─── Department ───────────────────────────────────────────────────────────────

class Department(Base):
    __tablename__ = "departments"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False)
    short_name = Column(String, nullable=True)
    description = Column(Text, nullable=True)
    category_name = Column(String, default="General")
    category_order = Column(Integer, default=0)
    display_order = Column(Integer, default=0)
    priority_level = Column(String, default="Normal")
    head_name = Column(String, nullable=True)
    head_designation = Column(String, nullable=True)
    color = Column(String, default="indigo")
    icon = Column(String, default="Building2")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())

    review_programs = relationship("ReviewProgram", back_populates="department", cascade="all, delete-orphan")
    tasks = relationship("Task", back_populates="department")
    agenda_points = relationship("AgendaPoint", back_populates="department", cascade="all, delete-orphan", order_by="AgendaPoint.order_index")
    meetings = relationship("DepartmentMeeting", back_populates="department", cascade="all, delete-orphan")
    employees = relationship("Employee", back_populates="department")
    data_grid = relationship("DeptDataGrid", back_populates="department", uselist=False, cascade="all, delete-orphan")
    document_attachments = relationship("DocumentAttachment", back_populates="department", cascade="all, delete-orphan")
    todo_items = relationship("TodoItem", back_populates="department")


# ─── Employee ─────────────────────────────────────────────────────────────────

class Employee(Base):
    __tablename__ = "employees"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    mobile_number = Column(String, nullable=False, index=True)
    display_username = Column(String, nullable=False, unique=True, index=True)
    is_active = Column(Boolean, default=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    department = relationship("Department", back_populates="employees")
    tasks = relationship("Task", back_populates="assigned_employee", foreign_keys="Task.assigned_employee_id")


# ─── Review Program / Session / Action Point / Checklist ─────────────────────

class ReviewProgram(Base):
    __tablename__ = "review_programs"
    id = Column(Integer, primary_key=True, index=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    review_frequency_days = Column(Integer, default=15)
    target_value = Column(String, nullable=True)
    achieved_value = Column(String, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())

    department = relationship("Department", back_populates="review_programs")
    review_sessions = relationship("ReviewSession", back_populates="program", cascade="all, delete-orphan")
    checklist_templates = relationship("ChecklistTemplate", back_populates="program", cascade="all, delete-orphan")


class ReviewSession(Base):
    __tablename__ = "review_sessions"
    id = Column(Integer, primary_key=True, index=True)
    program_id = Column(Integer, ForeignKey("review_programs.id"), nullable=False)
    scheduled_date = Column(Date, nullable=False)
    actual_date = Column(Date, nullable=True)
    status = Column(String, default="Scheduled")
    venue = Column(String, nullable=True)
    attendees = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    summary = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    program = relationship("ReviewProgram", back_populates="review_sessions")
    action_points = relationship("ActionPoint", back_populates="session", cascade="all, delete-orphan")
    checklist_responses = relationship("ChecklistResponse", back_populates="session", cascade="all, delete-orphan")


class ActionPoint(Base):
    __tablename__ = "action_points"
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("review_sessions.id"), nullable=False)
    description = Column(Text, nullable=False)
    assigned_to = Column(String, nullable=True)
    due_date = Column(Date, nullable=True)
    status = Column(String, default="Open")
    priority = Column(String, default="Normal")
    linked_task_id = Column(Integer, ForeignKey("tasks.id"), nullable=True)
    remarks = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    session = relationship("ReviewSession", back_populates="action_points")
    linked_task = relationship("Task", back_populates="action_points")


class ChecklistTemplate(Base):
    __tablename__ = "checklist_templates"
    id = Column(Integer, primary_key=True, index=True)
    program_id = Column(Integer, ForeignKey("review_programs.id"), nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    order_index = Column(Integer, default=0)
    created_at = Column(DateTime, server_default=func.now())

    program = relationship("ReviewProgram", back_populates="checklist_templates")
    responses = relationship("ChecklistResponse", back_populates="template_item")


class ChecklistResponse(Base):
    __tablename__ = "checklist_responses"
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("review_sessions.id"), nullable=False)
    template_id = Column(Integer, ForeignKey("checklist_templates.id"), nullable=False)
    is_checked = Column(Boolean, default=False)
    remarks = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    session = relationship("ReviewSession", back_populates="checklist_responses")
    template_item = relationship("ChecklistTemplate", back_populates="responses")


# ─── Task ─────────────────────────────────────────────────────────────────────
# Superset of ReviewDashboard's Task (department/employee links, attachments,
# steno workflow) and OpenTaskDashboardClaude's original Task (dynamic `data`
# JSON, scheduled_date/time) so nothing already relying on either shape breaks.

class Task(Base):
    __tablename__ = "tasks"
    id = Column(Integer, primary_key=True, index=True)
    task_number = Column(String, unique=True, index=True)
    description = Column(Text, nullable=True)
    image_url = Column(Text, nullable=True)
    assigned_agency = Column(String, nullable=True, index=True)
    allocated_date = Column(Date, nullable=True)
    time_given = Column(String, nullable=True)
    deadline_date = Column(Date, nullable=True)
    completion_date = Column(String, nullable=True)
    status = Column(String, default="Pending", index=True)
    priority = Column(String, default="Normal")
    is_pinned = Column(Boolean, default=False, index=True)
    is_today = Column(Boolean, default=False)
    steno_comment = Column(Text, nullable=True)
    remarks = Column(Text, nullable=True)
    steno_last_updated_at = Column(Date, nullable=True)
    provisional_complete = Column(Boolean, default=False)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    source = Column(String, default="manual")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    assigned_employee_id = Column(Integer, ForeignKey("employees.id"), nullable=True)
    secondary_assigned_employee_id = Column(Integer, ForeignKey("employees.id"), nullable=True)

    # --- carried over from the original OpenTaskDashboardClaude schema ---
    deadline_due_in = Column(String, nullable=True)
    scheduled_date = Column(Date, nullable=True)
    scheduled_time = Column(String, nullable=True)
    position = Column(Float, default=0.0)
    attachment_data = Column(Text, nullable=True)  # base64/URL string
    data = Column(JSON, default=dict)  # dynamic custom-form fields (see Organization.form_schema)

    department = relationship("Department", back_populates="tasks")
    action_points = relationship("ActionPoint", back_populates="linked_task")
    assigned_employee = relationship("Employee", back_populates="tasks", foreign_keys=[assigned_employee_id])
    secondary_assigned_employee = relationship("Employee", foreign_keys=[secondary_assigned_employee_id])
    assignee_links = relationship(
        "TaskAssignee", back_populates="task", order_by="TaskAssignee.position", cascade="all, delete-orphan",
    )
    attachments = relationship(
        "TaskAttachment", back_populates="task", order_by="TaskAttachment.uploaded_at", cascade="all, delete-orphan",
    )


class TaskAttachment(Base):
    __tablename__ = "task_attachments"
    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    file_url = Column(Text, nullable=False)
    original_filename = Column(String, nullable=True)
    file_type = Column(String, nullable=True)
    file_extension = Column(String, nullable=True)
    file_size = Column(Integer, nullable=True)
    uploaded_at = Column(DateTime, server_default=func.now())

    task = relationship("Task", back_populates="attachments")


class TaskAssignee(Base):
    __tablename__ = "task_assignees"
    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False, index=True)
    position = Column(Integer, nullable=False, default=0)

    task = relationship("Task", back_populates="assignee_links")
    employee = relationship("Employee")


# ─── Audit Log ────────────────────────────────────────────────────────────────

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, index=True)
    actor_user_id = Column(Integer, nullable=True, index=True)  # GlobalUser.id (no local FK: users are global)
    actor_username = Column(String, nullable=True, index=True)
    actor_role = Column(String, nullable=True, index=True)
    target_type = Column(String, nullable=False, index=True)
    target_id = Column(Integer, nullable=True, index=True)
    action = Column(String, nullable=False, index=True)
    summary = Column(Text, nullable=True)
    changes_json = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), index=True)


# ─── Personal To-do Items ─────────────────────────────────────────────────────

class TodoItem(Base):
    __tablename__ = "todo_items"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    details = Column(Text, nullable=True)
    due_date = Column(Date, nullable=True)
    reminder_at = Column(DateTime, nullable=True)
    status = Column(String, default="Open")
    priority = Column(String, default="Normal")
    order_index = Column(Integer, default=0)
    source = Column(String, default="manual")
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    assigned_employee_id = Column(Integer, ForeignKey("employees.id"), nullable=True)
    linked_task_id = Column(Integer, ForeignKey("tasks.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    department = relationship("Department", back_populates="todo_items")
    assigned_employee = relationship("Employee")
    linked_task = relationship("Task")


# ─── Department Agenda / Meetings / Data Grid / Documents ────────────────────

class AgendaPoint(Base):
    __tablename__ = "agenda_points"
    id = Column(Integer, primary_key=True, index=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False)
    title = Column(String, nullable=False)
    details = Column(Text, nullable=True)
    status = Column(String, default="Open")
    order_index = Column(Integer, default=0)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    department = relationship("Department", back_populates="agenda_points")


class DepartmentMeeting(Base):
    __tablename__ = "department_meetings"
    id = Column(Integer, primary_key=True, index=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False)
    scheduled_date = Column(Date, nullable=False)
    scheduled_time = Column(String, nullable=True)
    venue = Column(String, nullable=True)
    attendees = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    agenda_snapshot = Column(Text, nullable=True)
    action_table_columns = Column(Text, nullable=False, default='["Action Point","Owner","Timeline","Status","Remarks"]')
    action_table_rows = Column(Text, nullable=False, default='[]')
    status = Column(String, default="Scheduled")
    officer_phone = Column(String, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    department = relationship("Department", back_populates="meetings")
    document_attachments = relationship("DocumentAttachment", back_populates="meeting", cascade="all, delete-orphan")


class DeptDataGrid(Base):
    __tablename__ = "dept_data_grids"
    id = Column(Integer, primary_key=True, index=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False)
    columns = Column(Text, nullable=False, default='["Item","Target","Achieved","Remarks"]')
    rows = Column(Text, nullable=False, default='[]')
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    department = relationship("Department", back_populates="data_grid")


class DocumentAttachment(Base):
    __tablename__ = "document_attachments"
    id = Column(Integer, primary_key=True, index=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=False, index=True)
    meeting_id = Column(Integer, ForeignKey("department_meetings.id"), nullable=True, index=True)
    scope = Column(String, nullable=False, default="department")
    original_filename = Column(String, nullable=False)
    stored_filename = Column(String, nullable=False)
    file_path = Column(Text, nullable=False)
    mime_type = Column(String, nullable=True)
    file_extension = Column(String, nullable=True)
    file_size = Column(Integer, nullable=False, default=0)
    extracted_text = Column(Text, nullable=True)
    extraction_truncated = Column(Boolean, default=False)
    analysis_mode = Column(String, nullable=True)
    analysis_prompt = Column(Text, nullable=True)
    analysis_output = Column(Text, nullable=True)
    analysis_status = Column(String, nullable=False, default="Not Analyzed")
    analysis_error = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    department = relationship("Department", back_populates="document_attachments")
    meeting = relationship("DepartmentMeeting", back_populates="document_attachments")


# ─── Field Visits (data model kept for forward-compat / backup export; no
# dedicated router ported yet — see Integrations guide in the repo README) ───

class FieldVisitDraft(Base):
    __tablename__ = "field_visit_drafts"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    theme = Column(String, nullable=True, default="General")
    location = Column(String, nullable=True)
    village = Column(String, nullable=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True, index=True)
    focus_points = Column(Text, nullable=True)
    preferred_day = Column(String, nullable=True)
    map_link = Column(Text, nullable=True)
    est_duration_minutes = Column(Integer, default=120)
    planned_date = Column(Date, nullable=True)
    planned_time = Column(String, nullable=True)
    visit_places_note = Column(Text, nullable=True)
    people_going = Column(Text, nullable=True)
    status = Column(String, default="Draft")
    planner_event_id = Column(Integer, ForeignKey("planner_events.id"), nullable=True, index=True)
    order_index = Column(Integer, default=0)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    # NOTE: no relationship back to Department yet (field-visits router isn't
    # ported in this pass) — department_id above is a plain column so a
    # future port only needs to add the relationship, not migrate data.


class FieldVisitPlanningNote(Base):
    __tablename__ = "field_visit_planning_notes"
    id = Column(Integer, primary_key=True, index=True)
    note_text = Column(Text, nullable=True)
    home_base = Column(String, default="Collectorate")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class GramPanchayat(Base):
    __tablename__ = "gram_panchayats"
    __table_args__ = (
        UniqueConstraint("district", "block", "name", name="uq_gram_panchayats_district_block_name"),
    )
    id = Column(Integer, primary_key=True, index=True)
    district = Column(String, nullable=False, default="Dantewada", index=True)
    block = Column(String, nullable=False, index=True)
    name = Column(String, nullable=False, index=True)
    sample_villages = Column(Text, nullable=True)
    village_count = Column(Integer, default=0)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    map_x = Column(Float, nullable=True)
    map_y = Column(Float, nullable=True)
    is_active = Column(Boolean, default=True, index=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    visit_records = relationship("FieldVisitGPVisit", back_populates="gram_panchayat", cascade="all, delete-orphan")


class FieldVisitGPVisit(Base):
    __tablename__ = "field_visit_gp_visits"
    id = Column(Integer, primary_key=True, index=True)
    gp_id = Column(Integer, ForeignKey("gram_panchayats.id"), nullable=False, index=True)
    visited_on = Column(Date, nullable=False, index=True)
    visit_type = Column(String, default="exact")
    notes = Column(Text, nullable=True)
    source = Column(String, default="manual")
    created_at = Column(DateTime, server_default=func.now())

    gram_panchayat = relationship("GramPanchayat", back_populates="visit_records")


# ─── Planner (data model kept for forward-compat; no dedicated router
# ported yet) ──────────────────────────────────────────────────────────────

class PlannerEvent(Base):
    __tablename__ = "planner_events"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    date = Column(Date, nullable=False)
    time_slot = Column(String, nullable=True)
    duration_minutes = Column(Integer, default=60)
    event_type = Column(String, default="meeting")
    status = Column(String, default="Draft")
    color = Column(String, default="indigo")
    description = Column(Text, nullable=True)
    venue = Column(String, nullable=True)
    attendees = Column(Text, nullable=True)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True, index=True)
    department_meeting_id = Column(Integer, ForeignKey("department_meetings.id"), nullable=True, index=True)
    source = Column(String, default="manual")
    external_uid = Column(String, nullable=True, index=True)
    external_calendar = Column(String, nullable=True)
    is_locked = Column(Boolean, default=False)
    icloud_uid = Column(String, nullable=True, index=True)
    icloud_synced_at = Column(DateTime, nullable=True)
    review_session_id = Column(Integer, ForeignKey("review_sessions.id"), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class PlannerSettings(Base):
    __tablename__ = "planner_settings"
    id = Column(Integer, primary_key=True, index=True)
    slot_minutes = Column(Integer, default=30)
    slot_gap_minutes = Column(Integer, default=15)
    day_start = Column(String, default="10:00")
    day_end = Column(String, default="18:00")
    lunch_start = Column(String, default="13:30")
    lunch_end = Column(String, default="14:30")
    timezone = Column(String, default="Asia/Kolkata")
    apple_ics_url = Column(Text, nullable=True)
    outbound_ics_token = Column(String, nullable=True)
    recurring_blocks = Column(Text, default='[{"name":"Filework Time","days":[1,2,3,4,5],"start":"17:00","end":"18:00","color":"violet"}]')
    last_ics_sync_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


# ─── General Info knowledge base (data model kept for forward-compat; no
# dedicated router ported yet) ─────────────────────────────────────────────

class GeneralInfoProfile(Base):
    __tablename__ = "general_info_profiles"
    id = Column(Integer, primary_key=True, index=True)
    district_name = Column(String, nullable=False, default="District")
    headline = Column(String, nullable=True)
    overview_markdown = Column(Text, nullable=True)
    sections_json = Column(Text, nullable=False, default='[]')
    key_metrics_json = Column(Text, nullable=False, default='[]')
    raw_notes = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class GeneralInfoDocument(Base):
    __tablename__ = "general_info_documents"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    category = Column(String, nullable=False, default="reference")
    is_map = Column(Boolean, default=False)
    external_url = Column(Text, nullable=True)
    original_filename = Column(String, nullable=True)
    stored_filename = Column(String, nullable=True)
    file_path = Column(Text, nullable=True)
    mime_type = Column(String, nullable=True)
    file_extension = Column(String, nullable=True)
    file_size = Column(Integer, nullable=False, default=0)
    extracted_text = Column(Text, nullable=True)
    extraction_truncated = Column(Boolean, default=False)
    analysis_mode = Column(String, nullable=True)
    analysis_prompt = Column(Text, nullable=True)
    analysis_output = Column(Text, nullable=True)
    analysis_status = Column(String, nullable=False, default="Not Analyzed")
    analysis_error = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


def apply_non_destructive_migrations(engine) -> None:
    """Add any column present on a model above but missing from an existing
    tenant .db file (SQLAlchemy create_all() only creates missing *tables*).
    Generic — diffs Base.metadata against PRAGMA table_info instead of a
    hand-maintained per-table plan, since every tenant DB starts on today's
    schema already; this only matters for tenants created before a future
    column gets added."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            existing_cols = {c["name"] for c in inspector.get_columns(table.name)}
            for col in table.columns:
                if col.name in existing_cols:
                    continue
                try:
                    col_type = col.type.compile(dialect=engine.dialect)
                except Exception:
                    col_type = "TEXT"
                try:
                    conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col_type}'))
                    print(f"ℹ️  Tenant DB migration: added {table.name}.{col.name}")
                except OperationalError as exc:
                    if "non-constant default" not in str(exc):
                        raise
