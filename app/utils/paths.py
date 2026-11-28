"""All file locations. User data never lives in the installation directory."""
import os
import sys
from pathlib import Path


def app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def roaming() -> Path:
    return Path(os.environ.get("APPDATA", Path.home() / ".config")) / "DriveNest"


def local() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / ".cache")) / "DriveNest"


def config_file() -> Path:
    return roaming() / "rclone.conf"


def key_file() -> Path:
    return roaming() / "config.key"


def db_file() -> Path:
    return roaming() / "accounts.sqlite3"


def cache_root() -> Path:
    return local() / "Cache"


def logs_root() -> Path:
    return local() / "Logs"


def icon_file() -> Path:
    base = Path(getattr(sys, "_MEIPASS", app_root()))
    return base / "resources" / "icons" / "drivenest.ico"


def rclone_exe() -> Path:
    # Only trusted absolute locations: never search PATH or the current folder.
    return app_root() / "dependencies" / "rclone" / "rclone.exe"


def ensure_dirs() -> None:
    for p in (roaming(), cache_root(), logs_root()):
        p.mkdir(parents=True, exist_ok=True)
