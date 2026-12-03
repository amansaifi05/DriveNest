"""Original drive artwork drawn in code (no third-party logos)."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap

import sys
from pathlib import Path

from app.utils.paths import app_root, local

COLORS = {"Google Drive": "#2f855a", "Microsoft OneDrive": "#2563eb", "Dropbox": "#4f46e5",
          "Box": "#0e7490", "Amazon S3": "#c2410c", "MEGA": "#be123c", "WebDAV": "#7c3aed"}
CODES = {"Google Drive": "GD", "Microsoft OneDrive": "OD", "Dropbox": "DB", "Box": "BX",
         "Amazon S3": "S3", "MEGA": "MG", "WebDAV": "WD"}


def _custom(provider: str):
    """Official logo files you add yourself: resources/providers/<code>.png (e.g. GD.png)."""
    base = Path(getattr(sys, "_MEIPASS", app_root()))
    file = base / "resources" / "providers" / f"{CODES.get(provider, 'DN')}.png"
    pixmap = QPixmap(str(file)) if file.is_file() else QPixmap()
    return None if pixmap.isNull() else pixmap


def drive_pixmap(provider: str, size: int = 56) -> QPixmap:
    custom = _custom(provider)
    if custom:
        return custom.scaled(size * 2, size * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 56, size / 56)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(COLORS.get(provider, "#475569")))
    p.drawRoundedRect(QRectF(0, 0, 56, 56), 14, 14)
    p.setBrush(QColor("white"))
    # A small cloud above a disk with the drive letter.
    for x, y, d in ((13, 14, 15), (21, 7, 20), (32, 15, 13)):
        p.drawEllipse(QRectF(x, y, d, d))
    p.drawRoundedRect(QRectF(17, 19, 25, 10), 5, 5)
    p.drawRoundedRect(QRectF(8, 33, 40, 16), 4, 4)
    p.setBrush(QColor("#22c55e"))
    p.drawEllipse(QRectF(39, 39, 4, 4))
    p.setPen(QColor("#172033"))
    font = QFont("Segoe UI")
    font.setPixelSize(12)
    font.setBold(True)
    p.setFont(font)
    p.drawText(QRectF(11, 33, 26, 16), Qt.AlignVCenter | Qt.AlignLeft, CODES.get(provider, "DN"))
    p.end()
    return pixmap


def explorer_icon(provider: str) -> str:
    """Write this provider's icon as an .ico file for File Explorer and return its path."""
    folder = local() / "Icons"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{CODES.get(provider, 'DN')}.ico"
    if not drive_pixmap(provider, 128).save(str(path), "ICO"):
        raise OSError(f"Could not write {path}")
    return str(path)
