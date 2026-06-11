import json
import shutil
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Tuple

from .models import Task
from .storage import TaskStore


class SyncManager:
    def __init__(self, local_store: TaskStore, sync_dir: str, username: str):
        self.local_store = local_store
        self.sync_dir = Path(sync_dir)
        self.username = username
        self.remote_file = self.sync_dir / "tasks.json"
        self.user_file = self.sync_dir / f"user_{username}.json"

    def push(self) -> Dict[str, Any]:
        self.sync_dir.mkdir(parents=True, exist_ok=True)

        all_tasks = self.local_store.all_tasks()

        user_tasks_data = {
            "username": self.username,
            "updated_at": datetime.now().isoformat(),
            "pushed_by": self.username,
            "tasks": [t.to_dict() for t in all_tasks],
        }

        tmp_user = self.user_file.with_suffix(".tmp")
        with open(tmp_user, "w", encoding="utf-8") as f:
            json.dump(user_tasks_data, f, indent=2, ensure_ascii=False)
        shutil.move(str(tmp_user), str(self.user_file))

        self._merge_remote(all_tasks, author=self.username)

        return {
            "pushed": len(all_tasks),
            "user_file": str(self.user_file),
            "by": self.username,
        }

    def pull(self) -> Dict[str, Any]:
        if not self.sync_dir.exists():
            return {"pulled": 0, "added": 0, "updated": 0, "conflicts": 0,
                    "note": "共享目录不存在"}

        remote_tasks, sources = self._collect_remote_tasks()
        if not remote_tasks:
            return {"pulled": 0, "added": 0, "updated": 0, "conflicts": 0,
                    "note": "远程无任务"}

        total_added = 0
        total_updated = 0
        total_conflicts = 0

        for user, tasks in sources.items():
            result = self.local_store.merge_tasks(tasks, source_user=user)
            total_added += result["added"]
            total_updated += result["updated"]
            total_conflicts += result["conflicts"]

        return {
            "pulled": len(remote_tasks),
            "added": total_added,
            "updated": total_updated,
            "conflicts": total_conflicts,
            "sources": sorted(sources.keys()),
        }

    def sync(self) -> Dict[str, Any]:
        pull_result = self.pull()
        push_result = self.push()
        return {
            "pull": pull_result,
            "push": push_result,
        }

    def _collect_remote_tasks(self) -> Tuple[List[Task], Dict[str, List[Task]]]:
        tasks: List[Task] = []
        sources: Dict[str, List[Task]] = {}

        if not self.sync_dir.exists():
            return tasks, sources

        for f in self.sync_dir.glob("user_*.json"):
            if f.name == f"user_{self.username}.json":
                continue
            try:
                with open(f, "r", encoding="utf-8") as fp:
                    data = json.load(fp)
                username = data.get("username", data.get("pushed_by", f.stem.replace("user_", "")))
                file_tasks = []
                for item in data.get("tasks", []):
                    task = Task.from_dict(item)
                    if not task.created_by:
                        task.created_by = username
                    file_tasks.append(task)
                    tasks.append(task)
                sources[username] = file_tasks
            except (json.JSONDecodeError, KeyError, OSError):
                continue

        return tasks, sources

    def _merge_remote(self, local_tasks: List[Task], author: str = None):
        existing = []
        if self.remote_file.exists():
            try:
                with open(self.remote_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                existing = [Task.from_dict(item) for item in data.get("tasks", [])]
            except (json.JSONDecodeError, KeyError):
                existing = []

        merged = {t.id: t for t in existing}
        for task in local_tasks:
            if task.id not in merged or task.updated_at > merged[task.id].updated_at:
                merged[task.id] = task

        remote_data = {
            "updated_at": datetime.now().isoformat(),
            "updated_by": author or self.username,
            "tasks": [t.to_dict() for t in merged.values()],
        }

        tmp_file = self.remote_file.with_suffix(".tmp")
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(remote_data, f, indent=2, ensure_ascii=False)
        shutil.move(str(tmp_file), str(self.remote_file))

    def get_team_members(self) -> List[str]:
        if not self.sync_dir.exists():
            return []
        members = []
        for f in self.sync_dir.glob("user_*.json"):
            try:
                with open(f, "r", encoding="utf-8") as fp:
                    data = json.load(fp)
                name = data.get("username", f.stem.replace("user_", ""))
            except (json.JSONDecodeError, KeyError, OSError):
                name = f.stem.replace("user_", "")
            if name and name not in members:
                members.append(name)
        return sorted(members)

    def get_others_updates_since(self, since_hours: int = 24) -> List[Dict[str, Any]]:
        updates = []
        if not self.sync_dir.exists():
            return updates

        cutoff_ts = datetime.now().timestamp() - since_hours * 3600

        for f in self.sync_dir.glob("user_*.json"):
            if f.name == f"user_{self.username}.json":
                continue
            try:
                file_mtime = f.stat().st_mtime

                with open(f, "r", encoding="utf-8") as fp:
                    data = json.load(fp)

                username = data.get("username", data.get("pushed_by", f.stem.replace("user_", "")))

                tasks_data = data.get("tasks", [])

                recent_tasks = []
                seen_ids = set()
                for item in tasks_data:
                    task = Task.from_dict(item)

                    try:
                        upd_ts = datetime.fromisoformat(task.updated_at).timestamp()
                    except (ValueError, TypeError):
                        upd_ts = 0

                    if upd_ts < cutoff_ts:
                        continue

                    if task.id in seen_ids:
                        continue

                    task_updated_by = task.updated_by or ""
                    task_created_by = task.created_by or ""

                    last_real_actor = ""
                    for h in reversed(task.history):
                        if h.action != "synced_from":
                            last_real_actor = h.actor
                            break

                    was_updated_by_user = (
                        task_updated_by == username
                        or last_real_actor == username
                    )

                    push_time_match = abs(upd_ts - file_mtime) < 60

                    if was_updated_by_user or (push_time_match and task_created_by == username):
                        seen_ids.add(task.id)
                        recent_tasks.append(task)

                if recent_tasks:
                    updates.append({
                        "username": username,
                        "tasks": recent_tasks,
                        "count": len(recent_tasks),
                        "file_updated_at": datetime.fromtimestamp(file_mtime).strftime("%Y-%m-%d %H:%M"),
                    })
            except (json.JSONDecodeError, KeyError, OSError):
                continue

        updates.sort(key=lambda x: x["username"])
        return updates
