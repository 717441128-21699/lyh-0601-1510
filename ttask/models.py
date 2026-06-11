import uuid
import re
from datetime import datetime, date, timedelta
from typing import Optional, List, Dict, Any, Tuple


TASK_STATUS_TODO = "todo"
TASK_STATUS_IN_PROGRESS = "in_progress"
TASK_STATUS_DONE = "done"
TASK_STATUS_BLOCKED = "blocked"

ALL_STATUSES = [TASK_STATUS_TODO, TASK_STATUS_IN_PROGRESS, TASK_STATUS_DONE, TASK_STATUS_BLOCKED]

STATUS_NAMES_CN = {
    TASK_STATUS_TODO: "\u5f85\u529e",
    TASK_STATUS_IN_PROGRESS: "\u8fdb\u884c\u4e2d",
    TASK_STATUS_DONE: "\u5df2\u5b8c\u6210",
    TASK_STATUS_BLOCKED: "\u963b\u585e",
}

ACTION_NAMES_CN = {
    "create": "\u521b\u5efa",
    "edit": "\u7f16\u8f91",
    "start": "\u5f00\u59cb\u5904\u7406",
    "done": "\u5b8c\u6210",
    "block": "\u963b\u585e",
    "unblock": "\u89e3\u9664\u963b\u585e",
    "delete": "\u5220\u9664",
    "reassign": "\u5206\u914d",
    "synced_from": "\u540c\u6b65",
}

WEEKDAY_MAP = {
    "monday": 0, "mon": 0, "周一": 0, "星期一": 0,
    "tuesday": 1, "tue": 1, "周二": 1, "星期二": 1,
    "wednesday": 2, "wed": 2, "周三": 2, "星期三": 2,
    "thursday": 3, "thu": 3, "周四": 3, "星期四": 3,
    "friday": 4, "fri": 4, "周五": 4, "星期五": 4,
    "saturday": 5, "sat": 5, "周六": 5, "星期六": 5,
    "sunday": 6, "sun": 6, "周日": 6, "星期日": 6, "周天": 6,
}


def parse_date_input(text: str, base_date: date = None) -> Tuple[Optional[date], Optional[str]]:
    if not text:
        return None, "未提供日期"
    base = base_date or date.today()
    s = text.strip().lower()

    if s in ("today", "今天"):
        return base, None
    if s in ("tomorrow", "明天"):
        return base + timedelta(days=1), None
    if s in ("yesterday", "昨天"):
        return base - timedelta(days=1), None

    m = re.match(r"^next\s+(\S+)$", s)
    if m:
        key = m.group(1)
        if key in WEEKDAY_MAP:
            target_wd = WEEKDAY_MAP[key]
            current_wd = base.weekday()
            days_ahead = (target_wd - current_wd) % 7
            if days_ahead == 0:
                days_ahead = 7
            return base + timedelta(days=days_ahead), None
        return None, f"未知的星期 '{m.group(1)}'，可用: monday/tuesday/.../sunday 或 周一/周二/..."

    m = re.match(r"^this\s+(\S+)$", s)
    if m:
        key = m.group(1)
        if key in WEEKDAY_MAP:
            target_wd = WEEKDAY_MAP[key]
            current_wd = base.weekday()
            days_ahead = (target_wd - current_wd) % 7
            return base + timedelta(days=days_ahead), None
        return None, f"未知的星期 '{m.group(1)}'"

    m = re.match(r"^\+?(\d+)\s*d(?:ays?)?$", s)
    if m:
        return base + timedelta(days=int(m.group(1))), None
    m = re.match(r"^-(\d+)\s*d(?:ays?)?$", s)
    if m:
        return base - timedelta(days=int(m.group(1))), None

    m = re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$", text)
    if m:
        try:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            return date(y, mo, d), None
        except ValueError as e:
            return None, f"日期无效: {e}"

    m = re.match(r"^(\d{1,2})[-/.](\d{1,2})$", text)
    if m:
        try:
            mo, d = int(m.group(1)), int(m.group(2))
            y = base.year
            result = date(y, mo, d)
            if result < base:
                result = date(y + 1, mo, d)
            return result, None
        except ValueError as e:
            return None, f"日期无效: {e}"

    return None, (
        f"无法识别的日期格式: '{text}'\n"
        f"  支持的写法:\n"
        f"  - 相对日期: today / tomorrow / yesterday / 今天 / 明天\n"
        f"  - 下星期: next monday / next friday / 下周一 / next 周一\n"
        f"  - 本周星期: this wednesday / 本周三\n"
        f"  - 天数偏移: +3d / -2d / 5d\n"
        f"  - 完整日期: 2026-06-15 / 2026/6/15\n"
        f"  - 简写月日: 6-15 / 6/15 (今年或明年)"
    )


class HistoryEntry:
    def __init__(
        self,
        action: str,
        actor: str,
        timestamp: Optional[str] = None,
        changes: Optional[Dict[str, Any]] = None,
        note: str = "",
    ):
        self.action = action
        self.actor = actor
        self.timestamp = timestamp or datetime.now().isoformat()
        self.changes = changes or {}
        self.note = note

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action,
            "actor": self.actor,
            "timestamp": self.timestamp,
            "changes": self.changes,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "HistoryEntry":
        return cls(
            action=data.get("action", "unknown"),
            actor=data.get("actor", "unknown"),
            timestamp=data.get("timestamp"),
            changes=data.get("changes", {}),
            note=data.get("note", ""),
        )

    def __repr__(self) -> str:
        return f"[{self.timestamp}] {self.actor} -> {self.action}"


ACTION_CREATE = "create"
ACTION_EDIT = "edit"
ACTION_START = "start"
ACTION_DONE = "done"
ACTION_BLOCK = "block"
ACTION_UNBLOCK = "unblock"
ACTION_DELETE = "delete"
ACTION_REASSIGN = "reassign"
ACTION_SYNCED_FROM = "synced_from"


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
        updated_by: Optional[str] = None,
        history: Optional[List[HistoryEntry]] = None,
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
        self.updated_by = updated_by
        self.history: List[HistoryEntry] = history or []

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
            "updated_by": self.updated_by,
            "history": [h.to_dict() for h in self.history],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Task":
        history_data = data.get("history", [])
        history = [HistoryEntry.from_dict(h) for h in history_data] if history_data else []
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
            updated_by=data.get("updated_by"),
            history=history,
        )

    def touch(self, actor: Optional[str] = None):
        self.updated_at = datetime.now().isoformat()
        if actor:
            self.updated_by = actor

    def _snapshot(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "project": self.project,
            "assignee": self.assignee,
            "due_date": self.due_date,
            "description": self.description,
            "status": self.status,
            "blocked_reason": self.blocked_reason,
        }

    def _diff(self, old: Dict[str, Any], new: Dict[str, Any]) -> Dict[str, Any]:
        changes = {}
        for key in set(list(old.keys()) + list(new.keys())):
            ov = old.get(key)
            nv = new.get(key)
            if ov != nv:
                changes[key] = {"from": ov, "to": nv}
        return changes

    def add_history(self, action: str, actor: str, note: str = "",
                    changes: Optional[Dict[str, Any]] = None):
        entry = HistoryEntry(
            action=action,
            actor=actor,
            changes=changes or {},
            note=note,
        )
        self.history.append(entry)

    def mark_done(self, actor: Optional[str] = None):
        old = self._snapshot()
        self.status = TASK_STATUS_DONE
        self.completed_at = datetime.now().isoformat()
        self.touch(actor=actor)
        changes = self._diff(old, self._snapshot())
        self.add_history(ACTION_DONE, actor or (self.updated_by or "unknown"), changes=changes)

    def mark_blocked(self, reason: str, actor: Optional[str] = None):
        old = self._snapshot()
        self.status = TASK_STATUS_BLOCKED
        self.blocked_reason = reason
        self.touch(actor=actor)
        changes = self._diff(old, self._snapshot())
        self.add_history(ACTION_BLOCK, actor or (self.updated_by or "unknown"),
                         note=reason, changes=changes)

    def mark_started(self, actor: Optional[str] = None):
        old = self._snapshot()
        self.status = TASK_STATUS_IN_PROGRESS
        self.blocked_reason = ""
        self.touch(actor=actor)
        changes = self._diff(old, self._snapshot())
        self.add_history(ACTION_START, actor or (self.updated_by or "unknown"), changes=changes)

    def mark_unblocked(self, actor: Optional[str] = None):
        old = self._snapshot()
        self.status = TASK_STATUS_IN_PROGRESS
        prev_reason = self.blocked_reason
        self.blocked_reason = ""
        self.touch(actor=actor)
        changes = self._diff(old, self._snapshot())
        self.add_history(ACTION_UNBLOCK, actor or (self.updated_by or "unknown"),
                         note=f"之前阻塞原因: {prev_reason}", changes=changes)

    def apply_edit(self, actor: str, **kwargs) -> Dict[str, Any]:
        old = self._snapshot()
        for key, value in kwargs.items():
            if value is not None and hasattr(self, key):
                setattr(self, key, value)
        self.touch(actor=actor)
        changes = self._diff(old, self._snapshot())
        if changes:
            self.add_history(ACTION_EDIT, actor, changes=changes)
        return changes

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
