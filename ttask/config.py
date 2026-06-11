import os
import json
from pathlib import Path


def get_default_config_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "ttask"


def get_default_data_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "ttask"


class Config:
    def __init__(self, config_dir: Path = None, data_dir: Path = None):
        self.config_dir = config_dir or get_default_config_dir()
        self.data_dir = data_dir or get_default_data_dir()
        self.config_file = self.config_dir / "config.json"
        self.tasks_file = self.data_dir / "tasks.json"
        self.sync_dir = None
        self.username = None
        self._load()

    def _load(self):
        if self.config_file.exists():
            with open(self.config_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.sync_dir = data.get("sync_dir")
            self.username = data.get("username")
        else:
            self.username = os.environ.get("USER") or os.environ.get("USERNAME", "anonymous")

    def save(self):
        self.config_dir.mkdir(parents=True, exist_ok=True)
        data = {
            "sync_dir": self.sync_dir,
            "username": self.username,
        }
        with open(self.config_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def is_initialized(self) -> bool:
        return self.tasks_file.exists()
