"""Per-user File Explorer icon for mounted drive letters. Never overwrites other apps' settings."""
import os

ROOT = r"Software\Classes\Applications\Explorer.exe\Drives"
OWNER = "DriveNestOwner"


def _refresh():
    import ctypes
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)  # associations changed


def set_icon(letter: str, icon_path: str) -> bool:
    if os.name != "nt":
        return False
    import winreg
    base = rf"{ROOT}\{letter}"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base) as k:
            try:
                winreg.QueryValueEx(k, OWNER)
            except FileNotFoundError:
                return False  # someone else customised this letter
    except FileNotFoundError:
        pass
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as k:
        winreg.SetValueEx(k, OWNER, 0, winreg.REG_SZ, "1")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\DefaultIcon") as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, icon_path)
    _refresh()
    return True


def clear_icon(letter: str) -> None:
    if os.name != "nt":
        return
    import winreg
    base = rf"{ROOT}\{letter}"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base) as k:
            winreg.QueryValueEx(k, OWNER)
        for key in (base + r"\DefaultIcon", base):
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
        _refresh()
    except OSError:
        pass
