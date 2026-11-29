"""Drive letters as Windows really sees them (disks, USB, network and other cloud apps)."""
import os

from app.models.account import DRIVE_LETTERS

PREFERRED = "GHIJKLMNOPQRSTUVWXYZDEF"


def system_letters() -> set[str]:
    if os.name != "nt":
        return set()
    import ctypes
    mask = ctypes.windll.kernel32.GetLogicalDrives()
    return {chr(65 + i) for i in range(26) if mask & (1 << i)}


def exists(letter: str) -> bool:
    # The bitmask also catches empty card readers and disconnected network drives.
    return letter in system_letters() or os.path.exists(f"{letter}:\\")


def free_letters(accounts, keep_id=None, in_use=None) -> list[str]:
    used = set(system_letters() if in_use is None else in_use)
    used |= {a.letter for a in accounts if a.id != keep_id}
    return [x for x in DRIVE_LETTERS if x not in used]


def best_letter(free: list[str]) -> str | None:
    return next((x for x in PREFERRED if x in free), None)
