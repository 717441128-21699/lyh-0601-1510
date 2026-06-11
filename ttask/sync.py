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
            "tasks": [t.to_dict() for t in all_tasks],
        }

        with open(self.user_file, "w", encoding="utf-8") as f:
            json.dump(user_tasks_data, f, indent=2, ensure_ascii=False)

        self._merge_remote(all_tasks)

        return {
            "pushed": len(all_tasks),
            "user_file": str(self.user_file),
        }

    def pull(self) -> Dict[str, Any]:
        if not self.sync_dir.exists():
            return {"pulled": 0, "added": 0, "updated": 0, "conflicts": 0, "note": "共享目录不存在"}

        remote_tasks = self._collect_remote_tasks()
        if not remote_tasks:
            return {"pulled": 0, "added": 0, "updated": 0, "conflicts": 0, "note": "远程无任务"}

        result = self.local_store.merge_tasks(remote_tasks)
        result["pulled"] = len(remote_tasks)
        return result

    def sync(self) -> Dict[str, Any]:
        pull_result = self.pull()
        push_result = self.push()
        return {
            "pull": pull_result,
            "push": push_result,
        }

    def _collect_remote_tasks(self) -> List[Task]:
        tasks = []
        if not self.sync_dir.exists():
            return tasks

        for f in self.sync_dir.glob("user_*.json"):
            if f.name == f"user_{self.username}.json":
                continue
            try:
                with open(f, "r", encoding="utf-8") as fp:
                    data = json.load(fp)
                for item in data.get("tasks", []):
                    tasks.append(Task.from_dict(item))
            except (json.JSONDecodeError, KeyError):
                continue

        return tasks

    def _merge_remote(self, local_tasks: List[Task]):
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
            name = f.stem.replace("user_", "")
            members.append(name)
        return sorted(members)

    def get_others_updates_since(self, since_hours: int = 24) -> List[Dict[str, Any]]:
        updates = []
        if not self.sync_dir.exists():
            return updates

        cutoff = datetime.now().timestamp() - since_hours * 3600

        for f in self.sync_dir.glob("user_*.json"):
            if f.name == f"user_{self.username}.json":
                continue
            try:
                mtime = f.stat().st_mtime
                if mtime < cutoff:
                    continue
                with open(f, "r", encoding="utf-8") as fp:
                    data = json.load(fp)
                username = data.get("username", f.stem.replace("user_", ""))
                tasks_data = data.get("tasks", [])
                recent_tasks = []
                for item in tasks_data:
                    task = Task.from_dict(item)
                    try:
                        updated = datetime.fromisoformat(task.updated_at).timestamp()
                        if updated >= cutoff:
                            recent_tasks.append(task)
                    except (ValueError, TypeError):
                        continue
                if recent_tasks:
                    updates.append({
                        "username": username,
                        "tasks": recent_tasks,
                        "count": len(recent_tasks),
                    })
            except (json.JSONDecodeError, KeyError, OSError):
                continue

        return updates
