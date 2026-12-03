THEMES = {
    "light": dict(bg1="#dbe7ff", bg2="#efe3ff", text="#172033", muted="#5b6578", card="rgba(255,255,255,165)",
                  edge="rgba(255,255,255,210)", side="rgba(255,255,255,120)", field="#ffffff",
                  btn="rgba(255,255,255,200)", btnedge="#c9d2e0", hover="rgba(219,234,254,230)",
                  bar="#dbe4f5", dialog="#f1f4fb"),
    "dark": dict(bg1="#0b1226", bg2="#1d2352", text="#e8edff", muted="#a3aecb", card="rgba(255,255,255,22)",
                 edge="rgba(255,255,255,45)", side="rgba(8,13,34,150)", field="#1a2142",
                 btn="rgba(255,255,255,26)", btnedge="rgba(255,255,255,60)", hover="rgba(96,165,250,70)",
                 bar="#2a3260", dialog="#141a38"),
}
BADGES = {"good": ("#067647", "#dcfae6"), "bad": ("#b42318", "#fee4e2"),
          "wait": ("#93370d", "#fef0c7"), "off": ("#475467", "#eef1f6")}


def build_style(theme: str = "light") -> str:
    t = THEMES.get(theme, THEMES["light"])
    return """
QMainWindow { background: %(bg1)s; }
QDialog { background: %(dialog)s; }
QWidget { font-family: 'Segoe UI'; font-size: 10pt; color: %(text)s; }
QWidget#page, QWidget#cards, QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: 0; }
QFrame#sidebar { background: %(side)s; border: 0; border-right: 1px solid %(edge)s; }
QLabel { background: transparent; }
QLabel#brand { font-size: 17pt; font-weight: 700; }
QLabel#title { font-size: 22pt; font-weight: 700; }
QLabel#tile { font-size: 18pt; font-weight: 700; }
QLabel#name { font-size: 12pt; font-weight: 600; }
QLabel#muted { color: %(muted)s; }
QFrame#card, QFrame#tilebox, QFrame#banner, QFrame#row {
    background: %(card)s; border: 1px solid %(edge)s; border-radius: 14px; }
QFrame#card:hover, QFrame#row:hover { background: %(hover)s; border: 1px solid #3b82f6; }
QLineEdit, QComboBox, QSpinBox { background: %(field)s; border: 1px solid %(btnedge)s; border-radius: 6px; padding: 5px; }
QComboBox QAbstractItemView { background: %(field)s; color: %(text)s; }
QPushButton { background: %(btn)s; border: 1px solid %(btnedge)s; border-radius: 8px; padding: 7px 14px; }
QPushButton:hover { background: %(hover)s; }
QPushButton:disabled { color: %(muted)s; }
QPushButton#primary { background: #2563eb; border-color: #2563eb; color: white; font-weight: 600; }
QPushButton#primary:hover { background: #1d4ed8; }
QPushButton#danger { color: #ef4444; }
QPushButton#nav { border: 0; background: transparent; text-align: left; padding: 11px 14px; font-size: 10.5pt; }
QPushButton#nav:hover { background: %(hover)s; }
QPushButton#nav:checked { background: #3b82f6; color: white; font-weight: 600; }
QProgressBar { background: %(bar)s; border: 0; border-radius: 7px; height: 16px; text-align: center; }
QProgressBar::chunk { background: #60a5fa; border-radius: 7px; }
QToolTip { background: %(field)s; color: %(text)s; border: 1px solid %(btnedge)s; }
""" % t


def badge_style(kind: str) -> str:
    fg, bg = BADGES[kind]
    return f"color:{fg}; background:{bg}; border-radius:10px; padding:4px 10px; font-weight:600;"
