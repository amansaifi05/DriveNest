import re
from dataclasses import dataclass

CACHE_MODES = ("writes", "full", "off")
DRIVE_LETTERS = "DEFGHIJKLMNOPQRSTUVWXYZ"
_REMOTE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,63}")


def valid_remote_name(name: str) -> bool:
    """Remote names are also used in folder and log file names, so keep them strict."""
    return bool(_REMOTE.fullmatch(name))


@dataclass
class Account:
    remote: str
    provider: str
    label: str
    letter: str
    cache_mode: str = "writes"
    auto_mount: bool = True
    cache_max_gb: int = 10
    id: int | None = None

    def validate(self) -> None:
        self.letter = self.letter.upper().rstrip(":")
        if not valid_remote_name(self.remote):
            raise ValueError("Account ID may use only letters, numbers, '-' and '_' (it cannot start with '-').")
        if len(self.letter) != 1 or self.letter not in DRIVE_LETTERS:
            raise ValueError("Choose a drive letter from D: to Z:.")
        if self.cache_mode not in CACHE_MODES:
            raise ValueError("Unknown cache mode.")
        if not 1 <= int(self.cache_max_gb) <= 2000:
            raise ValueError("Cache size must be between 1 and 2000 GB.")
