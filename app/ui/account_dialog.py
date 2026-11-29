import logging

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QInputDialog,
                               QLabel, QLineEdit, QMessageBox, QProgressBar, QSpinBox, QVBoxLayout, QWidget)

from app.core import google_client
from app.core.cloud_manager import PROVIDERS, new_remote_id
from app.core.drives import best_letter, free_letters
from app.models.account import CACHE_MODES, Account
from app.ui.icons import drive_pixmap

log = logging.getLogger(__name__)


class DriveOptions(QWidget):
    """Drive letter, cache and auto-mount fields shared by the account dialogs."""

    def __init__(self, config, account=None):
        super().__init__()
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        # Only letters that neither Windows nor another DriveNest account is using.
        free = free_letters(config.accounts(), account.id if account else None)
        self.letter = QComboBox()
        self.letter.addItems([f"{x}:" for x in free])
        keep = account.letter if account and account.letter in free else best_letter(free)
        preferred = f"{keep}:"
        if self.letter.findText(preferred) >= 0:
            self.letter.setCurrentText(preferred)
        self.cache = QComboBox()
        self.cache.addItems(CACHE_MODES)
        self.size = QSpinBox()
        self.size.setRange(1, 2000)
        self.size.setSuffix(" GB")
        self.size.setValue(account.cache_max_gb if account else 10)
        self.auto = QCheckBox("Mount automatically when DriveNest starts")
        self.auto.setChecked(account.auto_mount if account else True)
        if account:
            self.cache.setCurrentText(account.cache_mode)
        form.addRow("Drive letter", self.letter)
        form.addRow("Cache mode", self.cache)
        form.addRow("Cache size limit", self.size)
        form.addRow(self.auto)

    def build(self, remote, provider, label, account_id=None) -> Account:
        account = Account(remote, provider, label or remote, self.letter.currentText(),
                          self.cache.currentText(), self.auto.isChecked(), self.size.value(), account_id)
        account.validate()
        return account


def _buttons(dialog, on_accept, text="Save"):
    box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    box.button(QDialogButtonBox.Save).setText(text)
    box.accepted.connect(on_accept)
    box.rejected.connect(dialog.reject)
    return box


class _Step(QThread):
    done = Signal(object, str)

    def __init__(self, call, parent):
        super().__init__(parent)
        self.call = call

    def run(self):
        try:
            self.done.emit(self.call(), "")
        except Exception as e:
            self.done.emit(None, str(e) or type(e).__name__)


class AddAccountDialog(QDialog):
    def __init__(self, cloud, config, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add cloud account")
        self.setMinimumWidth(460)
        self.cloud, self.config = cloud, config
        self.session = self.worker = self.account = self.pending = None
        layout = QVBoxLayout(self)
        self.top = QWidget()
        form = QFormLayout(self.top)
        self.provider = QComboBox()
        for p in PROVIDERS:
            self.provider.addItem(QIcon(drive_pixmap(p.name, 32)), p.name)
        self.label = QLineEdit("Google Drive")
        form.addRow("Provider", self.provider)
        form.addRow("Display name", self.label)
        layout.addWidget(self.top)
        self.extra = QWidget()
        self.extra_form = QFormLayout(self.extra)
        layout.addWidget(self.extra)
        self.options = DriveOptions(config)
        layout.addWidget(self.options)
        self.message = QLabel("Google, Microsoft, Dropbox and Box sign-in happens in your web browser.")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.box = _buttons(self, self.connect_account, "Connect")
        layout.addWidget(self.box)
        self.provider.currentIndexChanged.connect(self._provider_changed)
        self._provider_changed(0)

    def _provider_changed(self, index):
        provider = PROVIDERS[index]
        while self.extra_form.rowCount():
            self.extra_form.removeRow(0)
        self.inputs = {}
        for f in provider.fields:
            line = QLineEdit(f.default)
            if f.secret:
                line.setEchoMode(QLineEdit.Password)
            self.inputs[f.key] = line
            self.extra_form.addRow(f.label, line)
        names = {x.label for x in self.config.accounts()}
        name, n = provider.name, 2
        while name in names:
            name, n = f"{provider.name} {n}", n + 1
        self.label.setText(name)
        hint = "Google, Microsoft, Dropbox and Box sign-in happens in your web browser."
        if provider.type == "drive":
            hint += ("\nTo add a different Google account, choose it on the Google page "
                     "(use \u201cUse another account\u201d).")
            if not google_client.parameters():
                hint += "\nThis build has no DriveNest Google client ID yet."
        self.message.setText(hint)

    def connect_account(self):
        try:
            provider = PROVIDERS[self.provider.currentIndex()]
            self.pending = self.options.build(new_remote_id(provider.type), provider.name,
                                              self.label.text().strip())
            if any(a.letter == self.pending.letter for a in self.config.accounts()):
                raise ValueError("That drive letter is already assigned.")
            values = {k: v.text() for k, v in self.inputs.items()}
            self.session = self.cloud.new_session(self.pending.remote, provider, values)
        except Exception as e:
            QMessageBox.warning(self, "Check the details", str(e))
            return
        self._busy(True)
        self._run(self.session.start)

    def _busy(self, busy):
        for w in (self.top, self.extra, self.options, self.box.button(self.box.StandardButton.Save)):
            w.setEnabled(not busy)
        self.progress.setVisible(busy)
        if busy:
            self.message.setText("Connecting... If a browser opens, sign in and allow access there.")

    def _run(self, call):
        self.worker = _Step(call, self)
        self.worker.done.connect(self._step_done)
        self.worker.start()

    def _step_done(self, question, error):
        if not self.session:
            return  # cancelled
        if error:
            self._cleanup()
            self._busy(False)
            self.message.setText("Connection failed. You can try again.")
            QMessageBox.critical(self, "Connection failed", error)
        elif question:
            result = self._ask(question)
            if result is None:
                self.reject()
            else:
                state = question["State"]
                self._run(lambda: self.session.answer(state, result))
        else:
            try:
                self.account = self.config.save(self.pending)
            except Exception as e:
                QMessageBox.critical(self, "Save failed", f"{e}\nUse Import remote to add it.")
            self._cleanup()
            self.accept()

    def _ask(self, question):
        """Show one rclone setup question. Returns None if the user cancels."""
        option = question.get("Option") or {}
        text = option.get("Help", "").strip() or option.get("Name", "Value")
        if question.get("Error"):
            text = f"{question['Error']}\n\n{text}"
        default = option.get("DefaultStr")
        if default is None:
            raw = option.get("Default")
            default = "" if raw is None else str(raw).lower() if isinstance(raw, bool) else str(raw)
        examples = option.get("Examples") or []
        if option.get("Type") == "bool" and not examples:
            examples = [{"Value": "true", "Help": "Yes"}, {"Value": "false", "Help": "No"}]
        if examples:
            items = [f"{e['Value']}  -  {e.get('Help', '').splitlines()[0] if e.get('Help') else ''}"
                     for e in examples]
            values = [str(e["Value"]) for e in examples]
            current = values.index(default) if default in values else 0
            choice, ok = QInputDialog.getItem(self, "Account setup", text, items, current,
                                              not option.get("Exclusive", False))
            if not ok:
                return None
            return values[items.index(choice)] if choice in items else choice
        mode = QLineEdit.Password if option.get("IsPassword") else QLineEdit.Normal
        value, ok = QInputDialog.getText(self, "Account setup", text, mode, default)
        return value if ok else None

    def _cleanup(self):
        session, self.session = self.session, None
        if session:
            session.close()

    def reject(self):
        if self.worker and self.worker.isRunning():
            self.session.cancel()  # unblocks the waiting request
            self.worker.wait(10000)
        try:
            self._cleanup()
        except Exception:
            log.exception("Could not clean up account setup")
        super().reject()


class ImportRemoteDialog(QDialog):
    def __init__(self, remotes, config, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import an rclone remote")
        self.config = config
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.remote = QComboBox()
        self.remote.addItems(remotes)
        self.label = QLineEdit()
        self.label.setPlaceholderText("Display name (optional)")
        form.addRow("Remote", self.remote)
        form.addRow("Display name", self.label)
        layout.addLayout(form)
        self.options = DriveOptions(config)
        layout.addWidget(self.options)
        layout.addWidget(_buttons(self, self.save))

    def save(self):
        try:
            self.config.save(self.options.build(self.remote.currentText(), "Imported",
                                                self.label.text().strip()))
            self.accept()
        except Exception as e:
            QMessageBox.warning(self, "Check the details", str(e))


def edit_account(account, config, parent=None):
    dialog = QDialog(parent)
    dialog.setWindowTitle("Account settings")
    layout = QVBoxLayout(dialog)
    label = QLineEdit(account.label)
    layout.addWidget(label)
    options = DriveOptions(config, account)
    layout.addWidget(options)

    def save():
        try:
            config.save(options.build(account.remote, account.provider, label.text().strip(), account.id))
            dialog.accept()
        except Exception as e:
            QMessageBox.warning(dialog, "Check the details", str(e))

    layout.addWidget(_buttons(dialog, save))
    dialog.exec()
