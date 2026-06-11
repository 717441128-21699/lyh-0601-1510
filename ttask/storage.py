import json
import os
from pathlib import Path
from typing import List, Optional, Dict, Any
from datetime import datetime

from .models import Task, TASK_STATUS_TODO, TASK_STATUS_DONE, TASK_STATUS_BLOCKED, TASK_STATUS_IN_PROGRESS


class TaskStore:
    def __init__(self, tasks_file: Path):
        self.tasks_file = tasks_file
        self._tasks: Dict[str, Task] = {}
        self._loaded = False

    def _ensure_loaded(self):
        if not self._loaded:
            self.load()

    def load(self):
        self._tasks = {}
        if self.tasks_file.exists():
            with open(self.tasks_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            for item in data.get("tasks", []):
                task = Task.from_dict(item)
                self._tasks[task.id] = task
        self._loaded = True

    def save(self):
        self.tasks_file.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "version": 1,
            "updated_at": datetime.now().isoformat(),
            "tasks": [t.to_dict() for t in self._tasks.values()],
        }
        with open(self.tasks_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def add_task(self, task: Task) -> Task:
        self._ensure_loaded()
        self._tasks[task.id] = task
        self.save()
        return task

    def get_task(self, task_id: str) -> Optional[Task]:
        self._ensure_loaded()
        return self._tasks.get(task_id)

    def find_task_by_prefix(self, prefix: str) -> Optional[Task]:
        self._ensure_loaded()
        prefix = prefix.lower()
        matches = [t for t in self._tasks.values() if t.id.lower().startswith(prefix)]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            exact = [t for t in matches if t.id.lower() == prefix]
            if exact:
                return exact[0]
        return None

    def update_task(self, task: Task) -> Optional[Task]:
        self._ensure_loaded()
        if task.id in self._tasks:
            task.touch()
            self._tasks[task.id] = task
            self.save()
            return task
        return None

    def delete_task(self, task_id: str) -> bool:
        self._ensure_loaded()
        if task_id in self._tasks:
            del self._tasks[task_id]
            self.save()
            return True
        return False

    def list_tasks(
        self,
        project: Optional[str] = None,
        assignee: Optional[str] = None,
        status: Optional[str] = None,
        mine_only: bool = False,
        current_user: Optional[str] = None,
    ) -> List[Task]:
        self._ensure_loaded()
        tasks = list(self._tasks.values())

        if project:
            tasks = [t for t in tasks if t.project == project]

        if status:
            tasks = [t for t in tasks if t.status == status]

        if mine_only and current_user:
            tasks = [t for t in tasks if t.assignee == current_user or t.created_by == current_user]
        elif assignee:
            tasks = [t for t in tasks if t.assignee == assignee]

        tasks.sort(key=lambda t: (t.status != TASK_STATUS_BLOCKED, t.status != TASK_STATUS_TODO,
                                  t.status != TASK_STATUS_IN_PROGRESS, t.due_date or "9999-99-99"))
        return tasks

    def list_projects(self) -> List[str]:
        self._ensure_loaded()
        projects = sorted(set(t.project for t in self._tasks.values()))
        return projects

    def list_assignees(self) -> List[str]:
        self._ensure_loaded()
        assignees = sorted(set(t.assignee for t in self._tasks.values() if t.assignee))
        return assignees

    def get_stale_tasks(self, days: int = 7) -> List[Task]:
        self._ensure_loaded()
        return [t for t in self._tasks.values()
                if t.status != TASK_STATUS_DONE and t.days_since_updated() >= days]

    def get_today_completed(self) -> List[Task]:
        self._ensure_loaded()
        today = datetime.now().date().isoformat()
        result = []
        for t in self._tasks.values():
            if t.status == TASK_STATUS_DONE and t.completed_at:
                try:
                    completed_date = datetime.fromisoformat(t.completed_at).date().isoformat()
                    if completed_date == today:
                        result.append(t)
                except (ValueError, TypeError):
                    continue
        return result

    def get_active_tasks(self) -> List[Task]:
        self._ensure_loaded()
        return [t for t in self._tasks.values() if t.status in (TASK_STATUS_TODO, TASK_STATUS_IN_PROGRESS, TASK_STATUS_BLOCKED)]

    def merge_tasks(self, remote_tasks: List[Task]) -> Dict[str, Any]:
        self._ensure_loaded()
        added = 0
        updated = 0
        conflicts = 0

        for remote in remote_tasks:
            local = self._tasks.get(remote.id)
            if not local:
                self._tasks[remote.id] = remote
                added += 1
            else:
                remote_time = remote.updated_at
                local_time = local.updated_at
                if remote_time and remote_time > local_time:
                    self._tasks[remote.id] = remote
                    updated += 1
                elif remote_time and remote_time == local_time:
                    pass
                else:
                    conflicts += 1

        if added + updated > 0:
            self.save()

        return {"added": added, "updated": updated, "conflicts": conflicts}

    def all_tasks(self) -> List[Task]:
        self._ensure_loaded()
        return list(self._tasks.values())
