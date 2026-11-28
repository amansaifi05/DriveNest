import os
import sys

from app.utils.paths import app_root

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    exe = sys.executable.replace("python.exe", "pythonw.exe")
    return f'"{exe}" "{app_root() / "app" / "main.py"}" --minimized'


def set_startup(enabled: bool) -> None:
    if os.name != "nt":
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, "DriveNest", 0, winreg.REG_SZ, command())
        else:
            try:
                winreg.DeleteValue(k, "DriveNest")
            except FileNotFoundError:
                pass
