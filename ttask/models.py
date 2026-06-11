import uuid
from datetime import datetime, date
from typing import Optional, List, Dict, Any


TASK_STATUS_TODO = "todo"
TASK_STATUS_IN_PROGRESS = "in_progress"
TASK_STATUS_DONE = "done"
TASK_STATUS_BLOCKED = "blocked"

ALL_STATUSES = [TASK_STATUS_TODO, TASK_STATUS_IN_PROGRESS, TASK_STATUS_DONE, TASK_STATUS_BLOCKED]


class Task:
    def __init__(
        self,
        title: str,
        project: str = "default",
        assignee: Optional[str] = None,
        due_date: Optional[str] = None,
        description: str = "",
        status: str = TASK_STATUS_TODO,
        task_id: Optional[str] = None,
        created_at: Optional[str] = None,
        updated_at: Optional[str] = None,
        blocked_reason: str = "",
        completed_at: Optional[str] = None,
        created_by: Optional[str] = None,
    ):
        self.id = task_id or str(uuid.uuid4())[:8]
        self.title = title
        self.project = project
        self.assignee = assignee
        self.due_date = due_date
        self.description = description
        self.status = status
        self.created_at = created_at or datetime.now().isoformat()
        self.updated_at = updated_at or datetime.now().isoformat()
        self.blocked_reason = blocked_reason
        self.completed_at = completed_at
        self.created_by = created_by

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "project": self.project,
            "assignee": self.assignee,
            "due_date": self.due_date,
            "description": self.description,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "blocked_reason": self.blocked_reason,
            "completed_at": self.completed_at,
            "created_by": self.created_by,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Task":
        return cls(
            title=data["title"],
            project=data.get("project", "default"),
            assignee=data.get("assignee"),
            due_date=data.get("due_date"),
            description=data.get("description", ""),
            status=data.get("status", TASK_STATUS_TODO),
            task_id=data.get("id"),
            created_at=data.get("created_at"),
            updated_at=data.get("updated_at"),
            blocked_reason=data.get("blocked_reason", ""),
            completed_at=data.get("completed_at"),
            created_by=data.get("created_by"),
        )

    def touch(self):
        self.updated_at = datetime.now().isoformat()

    def mark_done(self):
        self.status = TASK_STATUS_DONE
        self.completed_at = datetime.now().isoformat()
        self.touch()

    def mark_blocked(self, reason: str):
        self.status = TASK_STATUS_BLOCKED
        self.blocked_reason = reason
        self.touch()

    def is_overdue(self) -> bool:
        if not self.due_date or self.status == TASK_STATUS_DONE:
            return False
        try:
            due = datetime.strptime(self.due_date, "%Y-%m-%d").date()
            return due < date.today()
        except ValueError:
            return False

    def days_since_updated(self) -> int:
        try:
            updated = datetime.fromisoformat(self.updated_at)
            delta = datetime.now() - updated
            return delta.days
        except (ValueError, TypeError):
            return 0

    def __repr__(self) -> str:
        return f"<Task {self.id} [{self.status}] {self.title}>"
