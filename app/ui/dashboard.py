from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QRadialGradient, QPainter
from PySide6.QtWidgets import (QAbstractButton, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
                               QMenu, QProgressBar, QPushButton, QScrollArea, QStackedWidget, QToolButton,
                               QVBoxLayout, QWidget)

from app.core.transfers import describe, human_size
from app.models.mount import MountState
from app.ui.icons import drive_pixmap
from app.ui.styles import THEMES, badge_style

CLOUD = {"checking": ("Checking cloud...", "wait"), "connected": ("● Connected", "good"),
         "disconnected": ("● Disconnected", "bad")}
DRIVE = {MountState.STOPPED: ("Unmounted", "off"), MountState.STARTING: ("Mounting...", "wait"),
         MountState.MOUNTED: ("Mounted", "good"), MountState.RETRYING: ("Retrying...", "wait"),
         MountState.FAILED: ("Mount failed", "bad")}
DOT = {"good": "#22c55e", "bad": "#ef4444", "wait": "#f59e0b", "off": "#94a3b8"}
COLUMNS = (("Drive", 60), ("Provider", 170), ("Status", 110), ("Used Space", 140))


def icon_button(text, tip, on_click):
    widget = QPushButton(text)
    widget.setToolTip(tip)
    widget.setCursor(Qt.PointingHandCursor)
    widget.setFixedSize(30, 30)
    widget.setStyleSheet("QPushButton{border:0;background:transparent;font-size:13pt;}"
                         "QPushButton:hover{background:rgba(120,140,200,60);border-radius:8px;}"
                         "QPushButton:disabled{color:rgba(130,140,160,120);}")
    widget.clicked.connect(lambda _=False: on_click())
    return widget


def label(text="", name=""):
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setTextFormat(Qt.PlainText)
    return widget


def button(text, on_click, name=""):
    widget = QPushButton(text)
    widget.setObjectName(name)
    widget.setCursor(Qt.PointingHandCursor)
    widget.clicked.connect(lambda _=False: on_click())
    return widget


def page():
    widget = QWidget()
    widget.setObjectName("page")
    return widget


def glass(widget, blur=28, y=10, alpha=70):
    """Soft drop shadow that gives a flat translucent panel some depth, like frosted glass."""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, y)
    color = QColor("#1e293b")
    color.setAlpha(alpha)
    effect.setColor(color)
    widget.setGraphicsEffect(effect)


class Switch(QAbstractButton):
    """Light/dark toggle. Checked = dark mode."""

    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setFixedSize(44, 24)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2563eb" if self.isChecked() else "#94a3b8"))
        p.drawRoundedRect(self.rect(), 12, 12)
        p.setBrush(QColor("white"))
        p.drawEllipse(22 if self.isChecked() else 2, 2, 20, 20)


class Tile(QFrame):
    def __init__(self, caption, provider):
        super().__init__()
        self.setObjectName("tilebox")
        glass(self, blur=22, y=6)
        row = QHBoxLayout(self)
        icon = QLabel()
        icon.setPixmap(drive_pixmap(provider, 38))
        row.addWidget(icon)
        column = QVBoxLayout()
        self.value = label("0", "tile")
        column.addWidget(self.value)
        column.addWidget(label(caption, "muted"))
        row.addLayout(column, 1)


def table_header():
    """Column captions above the drive table, so rows line up under a label."""
    row = QHBoxLayout()
    row.setContentsMargins(14, 0, 14, 2)
    for caption, width in COLUMNS:
        head = label(caption, "muted")
        head.setFixedWidth(width)
        row.addWidget(head)
    row.addWidget(label("Actions", "muted"), 1)
    return row


class DriveRow(QFrame):
    """One row of the Connected Drives table: Drive | Provider | Status | Used Space | Actions."""

    def __init__(self, account_id, emit):
        super().__init__()
        self.setObjectName("row")
        self.emit, self.account_id, self.action = emit, account_id, "mount"
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 10, 10, 10)

        self.picture, self.letter = QLabel(), label(name="name")
        drive_col = QHBoxLayout()
        drive_col.addWidget(self.picture)
        drive_col.addWidget(self.letter)
        self._fit(drive_col, COLUMNS[0][1])
        row.addLayout(drive_col)

        self.provider_icon, self.provider_name = QLabel(), label()
        provider_col = QHBoxLayout()
        provider_col.addWidget(self.provider_icon)
        provider_col.addWidget(self.provider_name)
        self._fit(provider_col, COLUMNS[1][1])
        row.addLayout(provider_col)

        self.dot, self.status_text = QLabel(), label()
        self.dot.setFixedSize(10, 10)
        status_col = QHBoxLayout()
        status_col.addWidget(self.dot)
        status_col.addWidget(self.status_text)
        self._fit(status_col, COLUMNS[2][1])
        row.addLayout(status_col)

        self.used = label(name="muted")
        self.used.setFixedWidth(COLUMNS[3][1])
        row.addWidget(self.used)

        row.addStretch(1)
        self.open_button = icon_button("📂", "Open drive", lambda: self.emit("open", self.account_id))
        row.addWidget(self.open_button)
        self.menu_button = QToolButton()
        self.menu_button.setText("⋯")
        self.menu_button.setCursor(Qt.PointingHandCursor)
        self.menu_button.setFixedSize(30, 30)
        self.menu_button.setPopupMode(QToolButton.InstantPopup)
        self.menu_button.setStyleSheet("QToolButton{border:0;background:transparent;font-size:14pt;}"
                                       "QToolButton::menu-indicator{width:0;}"
                                       "QToolButton:hover{background:rgba(120,140,200,60);border-radius:8px;}")
        menu = QMenu(self.menu_button)
        self.act_toggle = menu.addAction("Mount", lambda: self.emit(self.action, self.account_id))
        self.act_check = menu.addAction("Check connection", lambda: self.emit("check", self.account_id))
        self.act_edit = menu.addAction("Edit", lambda: self.emit("edit", self.account_id))
        menu.addSeparator()
        self.act_remove = menu.addAction("Remove", lambda: self.emit("remove", self.account_id))
        self.menu_button.setMenu(menu)
        row.addWidget(self.menu_button)

    @staticmethod
    def _fit(layout, width):
        holder = QWidget()
        holder.setLayout(layout)
        holder.setFixedWidth(width)

    def show_account(self, a, state, usage):
        if getattr(self, "provider", None) != a.provider:
            self.provider = a.provider
            self.picture.setPixmap(drive_pixmap(a.provider, 22))
            self.provider_icon.setPixmap(drive_pixmap(a.provider, 22))
        self.letter.setText(f"{a.letter}:")
        self.provider_name.setText(a.provider)
        text, kind = DRIVE[state]
        self.dot.setStyleSheet(f"background:{DOT[kind]}; border-radius:5px;")
        self.status_text.setText(text)
        used, total = usage if usage else (None, None)
        self.used.setText(f"{human_size(used)} / {human_size(total)}" if used is not None and total
                          else "—")
        live = state in (MountState.MOUNTED, MountState.STARTING, MountState.RETRYING)
        self.action = "unmount" if live else "mount"
        self.act_toggle.setText("Unmount" if live else "Mount")
        self.open_button.setEnabled(state == MountState.MOUNTED)
        self.act_edit.setEnabled(state not in (MountState.STARTING, MountState.RETRYING, MountState.MOUNTED))


class Card(QFrame):
    """One account on the My Drives page: icon, details, both statuses and its own buttons."""

    def __init__(self, account_id, emit):
        super().__init__()
        self.setObjectName("card")
        glass(self)
        self.provider, self.mounted_action = None, "mount"
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 14)
        top = QHBoxLayout()
        self.picture = QLabel()
        self.picture.setFixedSize(64, 64)
        top.addWidget(self.picture)
        names = QVBoxLayout()
        self.name, self.details = label(name="name"), label(name="muted")
        names.addWidget(self.name)
        names.addWidget(self.details)
        top.addLayout(names, 1)
        self.cloud, self.drive = QLabel(), QLabel()
        top.addWidget(self.cloud)
        top.addWidget(self.drive)
        outer.addLayout(top)
        self.error = label(name="muted")
        self.error.setWordWrap(True)
        outer.addWidget(self.error)
        self.upload_text, self.upload_files = label(name="name"), label(name="muted")
        self.upload_text.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        for widget in (self.upload_text, self.bar, self.upload_files):
            widget.hide()
            outer.addWidget(widget)
        row = QHBoxLayout()
        row.addStretch()
        self.toggle = button("Mount", lambda: emit(self.mounted_action, account_id), "primary")
        self.open = button("Open drive", lambda: emit("open", account_id))
        self.edit = button("Edit", lambda: emit("edit", account_id))
        for widget in (self.toggle, self.open, button("Check connection", lambda: emit("check", account_id)),
                       self.edit, button("Remove", lambda: emit("remove", account_id), "danger")):
            row.addWidget(widget)
        outer.addLayout(row)

    def _icon(self, size):
        if self.provider:
            self.picture.setPixmap(drive_pixmap(self.provider, size))

    def enterEvent(self, event):  # mouse reaches the card: the drive icon grows
        self._icon(64)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._icon(54)
        super().leaveEvent(event)

    def show_account(self, a, state, error, cloud, cloud_error):
        if self.provider != a.provider:
            self.provider = a.provider
            self._icon(54)
        self.name.setText(a.label)
        cache = "no cache" if a.cache_mode == "off" else f"{a.cache_mode} cache, {a.cache_max_gb} GB"
        auto = "auto-mount on" if a.auto_mount else "auto-mount off"
        self.details.setText(f"{a.provider}  ·  Drive {a.letter}:  ·  {cache}  ·  {auto}")
        self.picture.setToolTip(f"{a.provider} - drive {a.letter}:")
        for widget, (text, kind) in ((self.cloud, CLOUD[cloud]), (self.drive, DRIVE[state])):
            if widget.text() != text:
                widget.setText(text)
                widget.setStyleSheet(badge_style(kind))
        message = error or cloud_error
        self.error.setText(message[-300:])
        self.error.setToolTip(message)
        self.error.setVisible(bool(message))
        busy = state in (MountState.STARTING, MountState.RETRYING)
        mounted = state == MountState.MOUNTED
        self.mounted_action = "unmount" if mounted or busy else "mount"
        self.toggle.setText("Unmount" if mounted else "Cancel" if busy else "Mount")
        self.open.setEnabled(mounted)
        self.edit.setEnabled(not (mounted or busy))

    def show_upload(self, status, mounted, cache_off):
        """status is an UploadStatus, or None when progress is not available."""
        text, files, busy = "", "", False
        if mounted and cache_off:
            text = "Upload progress is not available with cache mode off."
        elif mounted and status is None:
            text = "Checking uploads..."
        elif mounted and not status.active:
            text = "✓ No uploads waiting"
        elif mounted:
            text, busy = describe(status), bool(status.uploading or status.waiting)
            lines = [f"{'⬆' if p is not None else '…'}  {name[-70:]}  —  "
                     f"{f'{p}%' if p is not None else 'waiting'}" for name, p in status.files[:4]]
            if len(status.files) > 4:
                lines.append(f"and {len(status.files) - 4} more")
            files = "\n".join(lines)
        self.upload_text.setText(text)
        self.upload_text.setVisible(bool(text))
        self.upload_files.setText(files)
        self.upload_files.setVisible(bool(files))
        self.bar.setVisible(busy)
        if busy:
            self.bar.setValue(status.percent)
            self.bar.setFormat(f"{status.percent}%")


class Dashboard(QWidget):
    action = Signal(str, int)

    def __init__(self):
        super().__init__()
        self.theme, self.cards, self.rows, self.nav = "light", {}, {}, {}
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._sidebar())
        self.stack = QStackedWidget()
        self.stack.addWidget(self._home())
        self.stack.addWidget(self._drives())
        root.addWidget(self.stack, 1)
        self.show_page(0)

    # ----- building -----
    def _sidebar(self):
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(220)
        glass(sidebar, blur=26, y=0, alpha=40)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(14, 18, 14, 14)
        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(drive_pixmap("DriveNest", 42))
        head.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(label("DriveNest", "brand"))
        names.addWidget(label("All Your Clouds. One Drive.", "muted"))
        head.addLayout(names, 1)
        side.addLayout(head)
        side.addSpacing(16)
        for text, key in (("⌂   Home", "home"), ("▤   My Drives", "drives"), ("⊕   Add Storage", "add"),
                          ("⚙   Settings", "settings"), ("ⓘ   About", "about")):
            nav = button(text, lambda k=key: self.go(k), "nav")
            nav.setCheckable(key in ("home", "drives"))
            self.nav[key] = nav
            side.addWidget(nav)
        side.addStretch()
        self.cache_label = label("Cache: calculating...", "muted")
        self.cache_label.setWordWrap(True)
        side.addWidget(self.cache_label)
        self.clean_button = button("🧹  Clean cache", lambda: self.action.emit("clean", 0))
        side.addWidget(self.clean_button)
        side.addSpacing(6)
        theme = QHBoxLayout()
        self.theme_label = label("Light Mode")
        self.switch = Switch()
        self.switch.clicked.connect(lambda _=False: self.action.emit("theme", 0))
        theme.addWidget(self.theme_label, 1)
        theme.addWidget(self.switch)
        side.addLayout(theme)
        return sidebar

    def _home(self):
        home = page()
        body = QVBoxLayout(home)
        body.setContentsMargins(26, 22, 26, 16)
        banner = QFrame()
        banner.setObjectName("banner")
        glass(banner, blur=32, y=10)
        row = QHBoxLayout(banner)
        text = QVBoxLayout()
        text.addWidget(label("Welcome to DriveNest", "title"))
        text.addWidget(label("Your cloud storage, mounted as local drives.", "muted"))
        text.addSpacing(8)
        add = button("+  Add Cloud Account", lambda: self.action.emit("add", 0), "primary")
        text.addWidget(add, 0, Qt.AlignLeft)
        row.addLayout(text, 1)
        big = QLabel()
        big.setPixmap(drive_pixmap("DriveNest", 110))
        row.addWidget(big)
        body.addWidget(banner)
        tiles = QHBoxLayout()
        self.tiles = {k: Tile(c, p) for k, c, p in (
            ("connected", "Connected Accounts", "Google Drive"), ("mounted", "Mounted Drives", "Dropbox"),
            ("storage", "Total Storage", "Microsoft OneDrive"), ("uploads", "Files to upload", "Box"))}
        for tile in self.tiles.values():
            tiles.addWidget(tile)
        body.addLayout(tiles)
        head = QHBoxLayout()
        head.addWidget(label("Connected Drives", "name"))
        head.addStretch()
        head.addWidget(button("View all →", lambda: self.show_page(1)))
        body.addLayout(head)
        table = QFrame()
        table.setObjectName("card")
        glass(table, blur=22, y=6)
        table_body = QVBoxLayout(table)
        table_body.setContentsMargins(4, 10, 4, 6)
        table_body.addLayout(table_header())
        self.home_list = QVBoxLayout()
        self.home_list.setSpacing(0)
        self.empty_home = label("No drives yet. Click “Add Cloud Account” to connect one.", "muted")
        self.empty_home.setContentsMargins(14, 10, 14, 10)
        self.home_list.addWidget(self.empty_home)
        table_body.addLayout(self.home_list)
        body.addWidget(table)
        body.addStretch()
        self.status = label(name="muted")
        self.status.setWordWrap(True)
        body.addWidget(self.status)
        return home

    def _drives(self):
        drives = page()
        body = QVBoxLayout(drives)
        body.setContentsMargins(26, 22, 26, 16)
        head = QHBoxLayout()
        head.addWidget(label("My Drives", "title"), 1)
        for text, key in (("Import remote", "import"), ("Advanced setup", "console"),
                          ("Updates", "updates"), ("Open logs", "logs")):
            head.addWidget(button(text, lambda k=key: self.action.emit(k, 0)))
        head.addWidget(button("+  Add", lambda: self.action.emit("add", 0), "primary"))
        body.addLayout(head)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        holder = QWidget()
        holder.setObjectName("cards")
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 6, 0, 0)
        self.list.setSpacing(12)
        self.empty = label("No drives yet. Click “Add” to connect one.", "muted")
        self.empty.setAlignment(Qt.AlignCenter)
        self.list.addWidget(self.empty)
        self.list.addStretch()
        scroll.setWidget(holder)
        body.addWidget(scroll, 1)
        return drives

    # ----- navigation and theme -----
    def go(self, key):
        if key in ("home", "drives"):
            self.show_page(0 if key == "home" else 1)
        else:
            self.action.emit(key, 0)

    def show_page(self, index):
        self.stack.setCurrentIndex(index)
        self.nav["home"].setChecked(index == 0)
        self.nav["drives"].setChecked(index == 1)

    def set_theme(self, theme):
        self.theme = theme
        self.switch.setChecked(theme == "dark")
        self.theme_label.setText("Dark Mode" if theme == "dark" else "Light Mode")
        self.update()

    def paintEvent(self, _):
        colors = THEMES[self.theme]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        base = QRadialGradient(self.width() * 0.5, self.height() * 0.5, max(self.width(), self.height()))
        base.setColorAt(0, QColor(colors["bg1"]))
        base.setColorAt(1, QColor(colors["bg2"]))
        p.fillRect(self.rect(), base)
        p.setPen(Qt.NoPen)
        # Soft blurred glow spots, like light through frosted glass (a true blur filter costs more to draw).
        for x, y, r, color, a in ((0.88, 0.08, 280, "#60a5fa", 85), (0.08, 0.92, 320, "#c084fc", 75),
                                  (0.55, 0.5, 360, "#93c5fd", 35)):
            cx, cy = self.width() * x, self.height() * y
            glow = QRadialGradient(cx, cy, r)
            near, far = QColor(color), QColor(color)
            near.setAlpha(a)
            far.setAlpha(0)
            glow.setColorAt(0, near)
            glow.setColorAt(1, far)
            p.setBrush(glow)
            p.drawEllipse(int(cx - r), int(cy - r), int(r * 2), int(r * 2))

    # ----- data -----
    def set_cache(self, text: str, cleaning: bool = False):
        self.cache_label.setText(f"Cache on this PC: {text}")
        self.clean_button.setEnabled(not cleaning)
        self.clean_button.setText("Cleaning..." if cleaning else "🧹  Clean cache")

    def set_storage(self, total_bytes, unknown: int):
        tile = self.tiles["storage"]
        tile.value.setText(human_size(total_bytes) if total_bytes else "—")
        tile.setToolTip(f"{unknown} account(s) don't report a storage limit, or haven't been checked yet."
                        if unknown else "")

    def set_status(self, rclone: bool, winfsp: bool, encryption: str, detail: str):
        self.status.setText(f"Rclone: {'Found' if rclone else 'Missing'}   ·   "
                            f"WinFsp: {'Installed' if winfsp else 'Missing'}   ·   "
                            f"Sign-in encryption: {encryption}")
        self.status.setToolTip(detail)

    def set_rows(self, rows):
        """Rows are (account, state, error, cloud, cloud_error); widgets are updated in place."""
        ids = [r[0].id for r in rows]
        if ids != list(self.cards):
            for widget in [*self.cards.values(), *self.rows.values()]:
                widget.hide()
                widget.deleteLater()
            self.cards = {i: Card(i, self.action.emit) for i in ids}
            self.rows = {i: DriveRow(i, self.action.emit) for i in ids}
            for position, i in enumerate(ids):
                self.list.insertWidget(position, self.cards[i])
                self.home_list.insertWidget(position, self.rows[i])
        self.empty.setVisible(not rows)
        self.empty_home.setVisible(not rows)
        for a, state, error, cloud, cloud_error, usage in rows:
            self.cards[a.id].show_account(a, state, error, cloud, cloud_error)
            self.rows[a.id].show_account(a, state, usage)
        self.tiles["connected"].value.setText(str(sum(r[3] == "connected" for r in rows)))
        self.tiles["mounted"].value.setText(str(sum(r[1] == MountState.MOUNTED for r in rows)))

    def set_uploads(self, rows, uploads):
        waiting = 0
        for account, state, *_ in rows:
            status = uploads.get(account.remote)
            waiting += (status.uploading + status.waiting) if status else 0
            self.cards[account.id].show_upload(status, state == MountState.MOUNTED, account.cache_mode == "off")
        self.tiles["uploads"].value.setText(str(waiting))
