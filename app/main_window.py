import logging
import os
import threading

from PySide6.QtCore import QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMainWindow, QMenu, QMessageBox, QStyle, QSystemTrayIcon

from app import __version__
from app.core import cache_manager, explorer_icons, winfsp
from app.core.transfers import human_size
from app.core.cloud_manager import CloudManager
from app.core.drives import best_letter, free_letters
from app.core.config_manager import ConfigManager
from app.core.mount_manager import DriveInUse, MountManager
from app.core.process_manager import ProcessManager
from app.core.rclone_manager import RcloneManager
from app.core.security_manager import SecurityManager
from app.core.startup import set_startup
from app.core.update_manager import UpdateManager
from app.models.mount import MountState
from app.ui.account_dialog import AddAccountDialog, ImportRemoteDialog, edit_account
from app.ui.dashboard import Dashboard
from app.ui.icons import explorer_icon
from app.ui.settings import SettingsDialog
from app.ui.styles import build_style
from app.utils.paths import logs_root

log = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    update_result = Signal(str)
    cloud_result = Signal(str, str, str)
    quota_result = Signal(str, object)
    upload_result = Signal(object)
    size_result = Signal(int)
    clean_result = Signal(object, object)

    def __init__(self, selftest: bool = False):
        super().__init__()
        self.selftest = selftest
        self.config = ConfigManager()
        self.security = SecurityManager()
        self.processes = ProcessManager()
        self.rclone = RcloneManager(self.security)
        self.mounts = MountManager(self.rclone, self.processes)
        self.cloud = CloudManager(self.config, self.rclone, self.processes)
        self.security_error = ""
        self.cloud_states = {}  # remote -> (state, error)
        self.current_id = 0
        self.uploads = {}  # remote -> UploadStatus
        self.polling = False
        self.icon_letters = set()
        self.upload_result.connect(self.uploads_checked)
        self.measuring = self.cleaning = False
        self.cache_bytes = None
        self.ticks = 0
        self.size_result.connect(self.size_checked)
        self.clean_result.connect(self.clean_finished)
        self.cloud_result.connect(self.cloud_checked)
        self.quota_result.connect(self.quota_checked)
        self.quotas = {}  # remote -> total bytes, or None if unknown
        self.setWindowTitle("DriveNest")
        self.resize(1100, 700)
        self.setMinimumSize(960, 560)
        self.view = Dashboard()
        self.apply_theme(self.config.get("theme", "light"))
        self.setCentralWidget(self.view)
        self.view.action.connect(self.dispatch)
        self.update_result.connect(lambda text: QMessageBox.information(self, "Updates", text))
        self.tray = self._make_tray()
        self.refresh()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)
        if not selftest:
            QTimer.singleShot(300, self.startup_tasks)
            self.cloud_timer = QTimer(self)
            self.cloud_timer.timeout.connect(self.check_all)
            self.cloud_timer.start(300_000)

    # ----- startup and tray -----
    def _make_tray(self):
        if self.selftest or not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        icon = QApplication.windowIcon()
        if icon.isNull():
            icon = self.style().standardIcon(QStyle.SP_DriveNetIcon)
        tray = QSystemTrayIcon(icon, self)
        tray.setToolTip("DriveNest")
        menu = QMenu(self)
        menu.addAction("Open DriveNest", self.show_window)
        menu.addAction("Quit", self.quit_app)
        tray.setContextMenu(menu)
        tray.activated.connect(lambda reason: reason == QSystemTrayIcon.Trigger and self.show_window())
        tray.show()
        return tray

    def show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def startup_tasks(self):
        self.protect_config()
        accounts = self.config.accounts()
        for account in accounts:
            if account.auto_mount:
                try:
                    self.mounts.mount(account)
                except Exception as e:
                    log.exception("Auto-mount failed for %s", account.remote)
                    self.notify(f"{account.label}: {e}", warning=True)
        self.refresh()
        self.check_all()
        if not accounts and self.isVisible():
            self.dispatch("add")

    def protect_config(self) -> bool:
        if os.name != "nt" or not self.rclone.exe.exists():
            return True
        try:
            self.security.ensure_encrypted(self.rclone.exe)
            self.security_error = ""
            return True
        except Exception as e:
            log.exception("Config encryption failed")
            self.security_error = str(e)
            self.notify("Saved sign-ins could not be encrypted.", warning=True)
            return False
        finally:
            self.refresh()

    def notify(self, message: str, warning: bool = False):
        self.statusBar().showMessage(message, 15000)
        if self.tray:
            icon = QSystemTrayIcon.Warning if warning else QSystemTrayIcon.Information
            self.tray.showMessage("DriveNest", message, icon, 6000)

    # ----- cloud connection -----
    def check_all(self):
        for account in self.config.accounts():
            self.check_cloud(account.remote)

    def check_cloud(self, remote: str):
        if self.cloud_states.get(remote, ("",))[0] == "checking" or not self.rclone.exe.exists():
            return
        self.cloud_states[remote] = ("checking", "")

        def work():
            try:
                self.cloud.check(remote)
                self.cloud_result.emit(remote, "connected", "")
            except Exception as e:
                self.cloud_result.emit(remote, "disconnected", str(e)[-500:] or type(e).__name__)
            self.quota_result.emit(remote, self.cloud.usage(remote))

        threading.Thread(target=work, daemon=True).start()

    def cloud_checked(self, remote: str, state: str, error: str):
        self.cloud_states[remote] = (state, error)
        self.refresh()

    def quota_checked(self, remote: str, usage):
        self.quotas[remote] = usage  # (used, total), either may be None
        self.refresh()

    # ----- state -----
    def tick(self):
        events = self.mounts.tick()
        for kind, message in events:
            self.notify(message, warning=kind != "mounted")
        self.refresh()
        self.sync_icons()
        self.poll_uploads()
        if self.ticks % 5 == 0:
            self.measure_cache()
        self.ticks += 1

    # ----- theme -----
    def apply_theme(self, theme: str):
        self.theme = theme if theme in ("light", "dark") else "light"
        self.setStyleSheet(build_style(self.theme))
        self.view.set_theme(self.theme)

    def toggle_theme(self):
        self.apply_theme("light" if self.theme == "dark" else "dark")
        self.config.set("theme", self.theme)

    # ----- cache -----
    def measure_cache(self):
        if self.measuring or self.cleaning:
            return
        self.measuring = True

        def work():
            try:
                size = cache_manager.cache_size()
            except OSError:
                size = -1
            self.size_result.emit(size)

        threading.Thread(target=work, daemon=True).start()

    def size_checked(self, size: int):
        self.measuring = False
        self.cache_bytes = None if size < 0 else size
        if not self.cleaning:
            self.view.set_cache("unavailable" if size < 0 else human_size(size))

    def clean_cache(self):
        if self.cleaning:
            return
        # Drives with unfinished (or unconfirmed) uploads are left alone.
        pause, skip, busy = [], set(), []
        for remote in list(self.mounts.mounts):
            if not self.mounts.active(remote):
                continue
            account = self.mounts.mounts[remote].account
            if self.mounts.state(remote) == MountState.MOUNTED and not self.mounts.unsafe_to_stop([remote]):
                pause.append(account)
            else:
                skip.add(remote)
                busy.append(account.label)
        text = "Remove uploaded files from the cache? Files not yet uploaded will be kept."
        if pause:
            text += ("\n\nThese drives will disconnect briefly and then reconnect. First save and close "
                     "any open files, and wait for copying to finish:\n" + ", ".join(a.label for a in pause))
        if busy:
            text += ("\n\nSkipped because they are busy or cannot be checked:\n" + ", ".join(busy))
        if QMessageBox.question(self, "Clean cache", text, QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) != QMessageBox.Yes:
            return
        # Check again: a copy may have started while the question was open.
        for account in list(pause):
            if self.mounts.unsafe_to_stop([account.remote]) or not self.mounts.active(account.remote):
                pause.remove(account)
                skip.add(account.remote)
        for account in pause:
            self.mounts.unmount(account.remote)
        self.sync_icons()
        self.cleaning = True
        self.view.set_cache("cleaning...", True)

        def work():
            try:
                result = cache_manager.clean(skip)
            except Exception as e:
                log.exception("Cache cleanup failed")
                result = e
            self.clean_result.emit(result, pause)

        threading.Thread(target=work, daemon=True).start()

    def clean_finished(self, result, paused):
        self.cleaning = False
        problems = []
        for account in paused:
            try:
                self.mounts.mount(account)
            except Exception as e:
                problems.append(f"{account.label}: {e}")
        if isinstance(result, Exception):
            text = f"Cleaning failed: {result}"
        else:
            text = f"Removed {result.removed} file(s) and freed {human_size(result.freed)}."
            if result.kept:
                text += f"\n{result.kept} file(s) were kept because they are not confirmed as uploaded."
            if result.errors:
                text += f"\n{result.errors} item(s) could not be removed."
        if problems:
            text += "\n\nCould not reconnect:\n" + "\n".join(problems)
        self.measure_cache()
        self.refresh()
        QMessageBox.information(self, "Clean cache", text)

    # ----- uploads and File Explorer icons -----
    def poll_uploads(self):
        remotes = [r for r in list(self.mounts.mounts) if self.mounts.state(r) == MountState.MOUNTED]
        if self.polling or not remotes:
            return
        self.polling = True

        def work():
            result = {}
            try:
                for remote in remotes:
                    result[remote] = self.mounts.upload_status(remote)
            except Exception:
                log.exception("Could not read upload progress")
            self.upload_result.emit(result)

        threading.Thread(target=work, daemon=True).start()

    def uploads_checked(self, result):
        self.polling = False
        for remote, status in result.items():
            old = self.uploads.get(remote)
            if old and (old.uploading or old.waiting) and status and not status.active:
                mount = self.mounts.mounts.get(remote)
                if mount:
                    self.notify(f"{mount.account.label}: no more uploads waiting.")
        self.uploads = result
        busy = sum(s.uploading + s.waiting for s in result.values() if s)
        if self.tray:
            self.tray.setToolTip(f"DriveNest - {busy} file(s) to upload" if busy else "DriveNest")
        self.refresh()

    def sync_icons(self):
        mounted = {m.account.letter: m.account.provider for m in self.mounts.mounts.values()
                   if m.state == MountState.MOUNTED}
        try:
            for letter in set(mounted) - self.icon_letters:
                explorer_icons.set_icon(letter, explorer_icon(mounted[letter]))
            for letter in self.icon_letters - set(mounted):
                explorer_icons.clear_icon(letter)
        except OSError:
            log.warning("Could not update File Explorer drive icons", exc_info=True)
        self.icon_letters = set(mounted)

    def refresh(self):
        encryption = ("Failed" if self.security_error else
                      "On" if self.security.is_encrypted() else "Not yet enabled")
        self.view.set_status(self.rclone.exe.exists(), winfsp.installed(), encryption, self.security_error)
        rows = [(a, self.mounts.state(a.remote), self.mounts.error(a.remote),
                 *self.cloud_states.get(a.remote, ("checking", "")),
                 self.quotas.get(a.remote, (None, None)))
                for a in self.config.accounts()]
        self.view.set_rows(rows)
        self.view.set_uploads(rows, self.uploads)
        totals = [self.quotas.get(a.remote, (None, None))[1] for a in self.config.accounts()]
        known = [v for v in totals if v]
        self.view.set_storage(sum(known) if known else None, sum(1 for v in totals if v is None))

    def dispatch(self, name: str, account_id: int = 0):
        self.current_id = account_id
        handlers = {"add": self.add_account, "import": self.import_remote, "console": self.console,
                    "mount": self.mount_selected, "unmount": self.unmount_selected, "open": self.open_drive,
                    "edit": self.edit_selected, "remove": self.remove_selected, "check": self.check_selected,
                    "clean": self.clean_cache, "theme": self.toggle_theme,
                    "settings": self.settings, "updates": self.check_updates,
                    "logs": lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(logs_root()))),
                    "about": self.about, "quit": self.quit_app}
        try:
            handlers[name]()
        except Exception as e:
            log.exception("Action %s failed", name)
            QMessageBox.critical(self, "DriveNest", str(e))
        self.refresh()

    def selected(self):
        account = next((a for a in self.config.accounts() if a.id == self.current_id), None)
        if not account:
            QMessageBox.information(self, "DriveNest", "That account no longer exists.")
        return account

    def confirm_stop(self, remotes=None) -> bool:
        problems = self.mounts.unsafe_to_stop(remotes)
        if not problems:
            return True
        text = ("Disconnecting now may leave changes that have not reached the cloud:\n\n"
                + "\n".join(problems)
                + "\n\nAlso close any files that are open on the drive.\nDisconnect anyway?")
        return QMessageBox.warning(self, "Uploads may be unfinished", text,
                                   QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes

    # ----- actions -----
    def add_account(self):
        self.rclone.require()
        if not self.protect_config():
            answer = QMessageBox.warning(self, "Encryption failed",
                                         "New sign-ins would be saved without encryption.\n\n"
                                         f"{self.security_error}\n\nContinue anyway?",
                                         QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
        dialog = AddAccountDialog(self.cloud, self.config, self)
        if dialog.exec() and dialog.account:
            self.check_cloud(dialog.account.remote)
            self.mount_account(dialog.account)

    def import_remote(self):
        remotes = self.cloud.unimported_remotes()
        if not remotes:
            QMessageBox.information(self, "Import", "No unused rclone remotes found.")
            return
        if ImportRemoteDialog(remotes, self.config, self).exec():
            self.check_all()

    def console(self):
        self.protect_config()
        self.rclone.open_console()
        QMessageBox.information(self, "Advanced setup", "Finish the setup in the console window, "
                                "quit it, then choose Import remote.")

    def mount_selected(self):
        if account := self.selected():
            self.mount_account(account)
            self.check_cloud(account.remote)

    def mount_account(self, account):
        if self.cleaning:
            raise RuntimeError("Wait for cache cleaning to finish.")
        try:
            self.mounts.mount(account)
        except DriveInUse as e:
            letter = best_letter(free_letters(self.config.accounts(), account.id))
            if not letter or QMessageBox.question(
                    self, "Drive letter in use", f"{e}\n\nUse {letter}: for {account.label} instead?",
                    QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
                return
            account.letter = letter
            self.config.save(account)
            self.mounts.mount(account)

    def check_selected(self):
        if account := self.selected():
            self.check_cloud(account.remote)

    def unmount_selected(self):
        if (account := self.selected()) and self.confirm_stop([account.remote]):
            self.mounts.unmount(account.remote)
            self.uploads.pop(account.remote, None)
            self.sync_icons()

    def open_drive(self):
        if account := self.selected():
            if self.mounts.state(account.remote) != MountState.MOUNTED:
                raise RuntimeError("Mount the drive first.")
            QDesktopServices.openUrl(QUrl.fromLocalFile(f"{account.letter}:\\"))

    def edit_selected(self):
        if account := self.selected():
            if self.mounts.active(account.remote):
                raise RuntimeError("Unmount the drive before changing its settings.")
            self.mounts.unmount(account.remote)
            edit_account(account, self.config, self)

    def remove_selected(self):
        account = self.selected()
        if not account:
            return
        box = QMessageBox(QMessageBox.Question, "Remove account",
                          f"Remove {account.label}? Your cloud files are not deleted.", parent=self)
        keep = box.addButton("Remove, keep sign-in", QMessageBox.AcceptRole)
        forget = box.addButton("Remove and forget sign-in", QMessageBox.DestructiveRole)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        if box.clickedButton() not in (keep, forget) or not self.confirm_stop([account.remote]):
            return
        self.mounts.unmount(account.remote)
        self.cloud.remove(account, delete_credentials=box.clickedButton() is forget)

    def settings(self):
        dialog = SettingsDialog(self.config, self)
        if dialog.exec():
            enabled, repository = dialog.values()
            set_startup(enabled)
            self.config.set("startup", "1" if enabled else "0")
            self.config.set("update_repository", repository)

    def check_updates(self):
        repository = self.config.get("update_repository")

        def work():
            try:
                manager = UpdateManager(__version__, repository)
                messages = manager.check(self.rclone.version())
                text = "\n\n".join(messages) or "No newer version found."
            except Exception as e:
                text = f"Could not check for updates: {e}"
            self.update_result.emit(text)

        self.notify("Checking for updates...")
        threading.Thread(target=work, daemon=True).start()

    def about(self):
        QMessageBox.about(self, "About DriveNest", (
            f"<b>DriveNest {__version__}</b><br>A home for all your cloud storage and drives<br>Open source, GPL-3.0-or-later.<br><br>"
            "WinFsp - Windows File System Proxy, Copyright (C) Bill Zissimopoulos<br>"
            "<a href='https://github.com/winfsp/winfsp'>https://github.com/winfsp/winfsp</a><br><br>"
            "Also uses Rclone, Qt/PySide6 and Python. See the THIRD_PARTY_LICENSES folder."))

    # ----- closing -----
    def closeEvent(self, event):
        if self.tray:
            event.ignore()
            self.hide()
            self.notify("DriveNest is still running in the tray. Your drives stay connected.")
        else:
            event.ignore()
            self.quit_app()

    def quit_app(self):
        if self.cleaning:
            self.notify("Wait for cache cleaning to finish.")
            return
        if not self.confirm_stop():
            return
        self.timer.stop()
        self.mounts.stop_all()
        self.sync_icons()
        if self.tray:
            self.tray.hide()
        QApplication.quit()
