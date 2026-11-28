from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLineEdit


class SettingsDialog(QDialog):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        form = QFormLayout(self)
        self.startup = QCheckBox("Start DriveNest when I sign in to Windows (in the tray)")
        self.startup.setChecked(config.get("startup") == "1")
        self.repository = QLineEdit(config.get("update_repository"))
        self.repository.setPlaceholderText("owner/name (optional)")
        form.addRow(self.startup)
        form.addRow("GitHub repository for app updates", self.repository)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self):
        return self.startup.isChecked(), self.repository.text().strip()
