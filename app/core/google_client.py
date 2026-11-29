"""DriveNest's own Google OAuth client, added to the installer at build time.

One client identifies the app; every user still signs in to their own Google account.
The file is never committed to the repository.
"""
import json
import sys
from pathlib import Path

from app.utils.paths import app_root


def client_file() -> Path:
    base = Path(getattr(sys, "_MEIPASS", app_root()))
    return base / "resources" / "oauth" / "google.json"


def parameters() -> dict:
    try:
        data = json.loads(client_file().read_text(encoding="utf-8-sig"))
        cid, secret = data["client_id"].strip(), data["client_secret"].strip()
    except (OSError, ValueError, KeyError, AttributeError):
        return {}
    return {"client_id": cid, "client_secret": secret} if cid and secret else {}
