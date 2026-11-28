import os
from pathlib import Path


def installed() -> bool:
    if os.name != "nt":
        return False
    roots = (os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
             os.environ.get("ProgramFiles", r"C:\Program Files"))
    return any((Path(x) / "WinFsp" / "bin" / "winfsp-x64.dll").exists() for x in roots)


def require() -> None:
    if os.name != "nt":
        raise RuntimeError("Mounting cloud drives requires Windows.")
    if not installed():
        raise RuntimeError("WinFsp is missing. Run DriveNestSetup.exe again and approve the driver installation.")
