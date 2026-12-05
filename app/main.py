import sys
from pathlib import Path

if __package__ in (None, ""):
    # Allow "python app\\main.py" from any folder (used by Windows startup).
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from app.main_window import MainWindow
from app.utils.logger import setup_logging
from app.utils.paths import ensure_dirs, icon_file, local


def save_preview(window, path: str) -> None:
    """Draw the dashboard with sample accounts (used by the build to review the layout)."""
    from app.models.account import Account
    from app.models.mount import MountState
    window.timer.stop()
    window.view.set_status(True, True, "On", "")
    window.view.set_rows([
        (Account("a", "Google Drive", "Personal photos", "G", id=1), MountState.MOUNTED, "", "connected", "",
         (2_400_000_000, 16_106_127_360)),
        (Account("b", "Microsoft OneDrive", "Work files", "H", id=2), MountState.STOPPED, "", "connected", "",
         (1_800_000_000, 5_368_709_120)),
        (Account("c", "Dropbox", "Old account", "I", id=3), MountState.FAILED,
         "I: is already used by another drive on this PC.", "disconnected", "", (None, None))])
    from app.core.transfers import UploadStatus
    window.view.set_uploads([(Account("a", "Google Drive", "p", "G", id=1), MountState.MOUNTED)],
                            {"a": UploadStatus((("Photos/IMG_001.jpg", 62), ("Videos/trip.mp4", None)),
                                               1, 1, 0, 38, 52_000_000, 1_500_000)})
    window.view.set_cache("1.2 GB")
    window.view.set_storage(12_500_000_000_000, 0)
    for theme, suffix in (("light", ""), ("dark", "-dark")):
        window.apply_theme(theme)
        for page, name in ((0, "home"), (1, "drives")):
            window.view.show_page(page)
            QApplication.processEvents()
            window.grab().save(path.replace(".png", f"-{name}{suffix}.png"))


def main() -> int:
    ensure_dirs()
    setup_logging()
    preview = sys.argv[sys.argv.index("--screenshot") + 1] if "--screenshot" in sys.argv else ""
    selftest = bool(preview) or "--selftest" in sys.argv
    app = QApplication(sys.argv)
    app.setApplicationName("DriveNest")
    app.setWindowIcon(QIcon(str(icon_file())))
    app.setQuitOnLastWindowClosed(False)

    lock = QLockFile(str(local() / "drivenest.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        if not selftest:
            QMessageBox.information(None, "DriveNest", "DriveNest is already running. Look in the system tray.")
        return 1 if selftest else 0

    if sys.platform == "win32":
        # Lets the installer detect a running copy instead of force-closing drives.
        import ctypes
        app.mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "DriveNestAppMutex")

    window = MainWindow(selftest=selftest)
    if "--minimized" not in sys.argv or window.tray is None:
        window.show()
    if preview:
        QTimer.singleShot(500, lambda: save_preview(window, preview))
    if selftest:
        QTimer.singleShot(1000, app.quit)
    code = app.exec()
    window.mounts.stop_all()
    window.sync_icons()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
