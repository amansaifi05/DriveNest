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


def main() -> int:
    ensure_dirs()
    setup_logging()
    selftest = "--selftest" in sys.argv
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
    if selftest:
        QTimer.singleShot(1000, app.quit)
    code = app.exec()
    window.mounts.stop_all()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
