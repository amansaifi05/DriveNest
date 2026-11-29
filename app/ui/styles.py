STYLE = """
QMainWindow, QDialog, QWidget#content, QWidget#cards, QScrollArea { background: #f5f7fb; border: 0; }
QWidget { font-family: 'Segoe UI'; font-size: 10pt; color: #172033; }
QFrame#sidebar { background: #101a33; }
QFrame#sidebar QLabel { color: white; background: transparent; }
QFrame#sidebar QPushButton { color: #d6def0; background: transparent; border: 0; text-align: left; padding: 10px 14px; }
QFrame#sidebar QPushButton:hover { background: #1e2c52; color: white; }
QLabel#brand { font-size: 17pt; font-weight: 700; }
QLabel#title { font-size: 18pt; font-weight: 700; }
QLabel#name { font-size: 12pt; font-weight: 600; }
QLabel#muted { color: #667085; }
QFrame#card { background: white; border: 1px solid #e3e8f2; border-radius: 12px; }
QLineEdit, QComboBox, QSpinBox { background: white; border: 1px solid #d5dce7; border-radius: 5px; padding: 5px; }
QProgressBar { background: #e8edf7; border: 0; border-radius: 7px; height: 16px; text-align: center; }
QProgressBar::chunk { background: #60a5fa; border-radius: 7px; }
QPushButton { background: white; border: 1px solid #c9d2e0; border-radius: 7px; padding: 7px 14px; }
QPushButton:hover { background: #edf3ff; }
QPushButton:disabled { color: #98a2b3; background: #f2f4f7; }
QPushButton#primary { background: #2563eb; border-color: #2563eb; color: white; font-weight: 600; }
QPushButton#primary:hover { background: #1d4ed8; }
QPushButton#danger { color: #b42318; }
"""

BADGES = {"good": ("#067647", "#dcfae6"), "bad": ("#b42318", "#fee4e2"),
          "wait": ("#93370d", "#fef0c7"), "off": ("#475467", "#eef1f6")}


def badge_style(kind: str) -> str:
    fg, bg = BADGES[kind]
    return f"color:{fg}; background:{bg}; border-radius:10px; padding:4px 10px; font-weight:600;"
