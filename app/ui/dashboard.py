from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)


class Dashboard(QWidget):
    action = Signal(str)

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        title = QLabel("DriveNest")
        title.setObjectName("title")
        layout.addWidget(title)
        layout.addWidget(QLabel("A home for all your cloud storage and drives"))
        layout.addLayout(self._buttons([("Add cloud account", "add"), ("Import remote", "import"),
                                        ("Advanced setup", "console")]))
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Account", "Provider", "Drive", "Cache", "Auto-mount", "Status"])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout.addWidget(self.table, 1)
        layout.addLayout(self._buttons([("Mount", "mount"), ("Unmount", "unmount"), ("Open drive", "open"),
                                        ("Edit", "edit"), ("Remove", "remove")]))
        layout.addLayout(self._buttons([("Settings", "settings"), ("Check for updates", "updates"),
                                        ("Open logs", "logs"), ("About", "about"), ("Quit", "quit")]))

    def _buttons(self, items):
        row = QHBoxLayout()
        for text, name in items:
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, n=name: self.action.emit(n))
            row.addWidget(button)
        row.addStretch()
        return row

    def set_status(self, rclone: bool, winfsp: bool, encryption: str, detail: str):
        self.status.setText(f"Rclone: {'Found' if rclone else 'Missing'}    |    "
                            f"WinFsp: {'Installed' if winfsp else 'Missing'}    |    "
                            f"Sign-in encryption: {encryption}")
        self.status.setToolTip(detail)

    def selected_id(self):
        row = self.table.currentRow()
        if row < 0 or not self.table.selectionModel().hasSelection():
            return None
        return self.table.item(row, 0).data(Qt.UserRole)

    def set_rows(self, rows):
        """Update cells in place so the selection survives the once-a-second refresh."""
        ids = [a.id for a, _, _ in rows]
        current = [self.table.item(r, 0).data(Qt.UserRole) for r in range(self.table.rowCount())]
        if ids != current:
            self.table.clearContents()
            self.table.setRowCount(len(rows))
        for r, (a, state, error) in enumerate(rows):
            values = [a.label, a.provider, f"{a.letter}:", f"{a.cache_mode} ({a.cache_max_gb} GB)"
                      if a.cache_mode != "off" else "off", "Yes" if a.auto_mount else "No", state.value]
            for c, value in enumerate(values):
                item = self.table.item(r, c)
                if item is None:
                    item = QTableWidgetItem()
                    self.table.setItem(r, c, item)
                item.setText(value)
                item.setToolTip(error)
            self.table.item(r, 0).setData(Qt.UserRole, a.id)
