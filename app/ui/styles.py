THEMES = {
    "light": dict(bg1="#c9dcff", bg2="#e7d9ff", text="#172033", muted="#5b6578", card="rgba(255,255,255,135)",
                  edge="rgba(255,255,255,225)", side="rgba(255,255,255,95)", field="rgba(255,255,255,210)",
                  btn="rgba(255,255,255,170)", btnedge="rgba(255,255,255,230)", hover="rgba(219,234,254,235)",
                  bar="rgba(219,228,245,220)", dialog="rgba(241,244,251,245)"),
    "dark": dict(bg1="#070b1c", bg2="#1a2152", text="#e8edff", muted="#a3aecb", card="rgba(255,255,255,16)",
                 edge="rgba(255,255,255,40)", side="rgba(6,10,28,140)", field="rgba(255,255,255,18)",
                 btn="rgba(255,255,255,20)", btnedge="rgba(255,255,255,55)", hover="rgba(96,165,250,65)",
                 bar="rgba(255,255,255,22)", dialog="rgba(18,23,48,245)"),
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
    background: %(card)s; border: 1px solid %(edge)s; border-radius: 16px; }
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
