"""Sado qorong'i mavzusi: barcha ranglar shu yerda (bitta joydan o'zgartiriladi).

G'oya: tibbiy asbob paneli — chuqur ko'k-qora fon, kartalar biroz ko'tarilgan, asosiy amal ko'k,
lab va shoshilinch narsalar marjon-qizil, tayyor narsa yashil.
"""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

BG = "#0a0f17"         # oyna foni
PANEL = "#0f1622"      # chap panel / ichki fon
CARD = "#141c29"       # kartalar, jadval
RAISED = "#1a2433"     # tugmalar, maydonlar
HOVER = "#223047"
BORDER = "#253247"
TEXT = "#e8edf5"
MUTED = "#8593a8"
FAINT = "#5b687c"
ACCENT = "#5b8cff"     # asosiy amal
ACCENT_HI = "#7aa3ff"
LIP = "#ff6b6b"        # lab, shoshilinch
OK = "#34d399"
WARN = "#fbbf24"
DANGER = "#ef4444"
VIDEO_BG = "#060a10"
OK_TINT = "#10302a"    # jadval: tayyor qator
WARN_TINT = "#33290f"  # jadval: chala qator

MONO = "Cascadia Mono, Consolas, monospace"

QSS = f"""
* {{ outline: 0; }}
QWidget {{ font-size: 14px; color: {TEXT}; }}
QMainWindow, QDialog {{ background: {BG}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
QSplitter::handle {{ background: {BG}; width: 8px; }}
QSplitter::handle:hover {{ background: {BORDER}; }}
QToolTip {{ background: {RAISED}; color: {TEXT}; border: 1px solid {BORDER}; padding: 6px 8px; border-radius: 6px; }}

/* tugmalar */
QPushButton {{ padding: 9px 16px; border-radius: 10px; border: 1px solid {BORDER}; background: {RAISED}; color: {TEXT}; }}
QPushButton:hover {{ background: {HOVER}; border-color: #34445e; }}
QPushButton:pressed {{ background: {BORDER}; }}
QPushButton:disabled {{ color: {FAINT}; background: {CARD}; border-color: {CARD}; }}
QPushButton#primary {{ border: none; font-weight: 600; color: white;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4f7dff, stop:1 #6f6dff); }}
QPushButton#primary:hover {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #6a92ff, stop:1 #8583ff); }}
QPushButton#primary:disabled {{ background: {RAISED}; color: {FAINT}; }}
QPushButton#danger {{ border: 1px solid #7f2a2a; font-weight: 600; color: #ffe4e4; min-height: 22px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #b42b2b, stop:1 #8f1f22); }}
QPushButton#danger:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #d23838, stop:1 #a8262a); }}
QPushButton#cand {{ font-size: 20px; padding: 14px 18px; text-align: left; border-radius: 12px; background: {CARD}; }}
QPushButton#cand:hover {{ border-color: {ACCENT}; background: #18233a; }}

/* matnlar */
QLabel {{ background: transparent; }}
QLabel#big {{ font-size: 40px; font-weight: 700; color: {TEXT}; }}
QLabel#prompt {{ font-size: 30px; font-weight: 700; color: {ACCENT_HI}; }}
QLabel#warn {{ color: {WARN}; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#dots {{ font-size: 26px; color: {OK}; letter-spacing: 2px; }}
QLabel#count {{ font-size: 18px; font-weight: 600; color: {TEXT}; }}
QLabel#brand {{ font-size: 44px; font-weight: 800; color: {TEXT}; letter-spacing: 1px; }}

/* bo'limlar */
QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 14px; background: {CARD}; top: -1px; }}
QTabBar {{ qproperty-drawBase: 0; }}
QTabBar::tab {{ padding: 10px 20px; margin-right: 4px; color: {MUTED}; background: transparent;
    border: none; border-bottom: 2px solid transparent; font-weight: 600; }}
QTabBar::tab:hover {{ color: {TEXT}; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {ACCENT}; }}

QGroupBox {{ font-weight: 600; border: 1px solid {BORDER}; border-radius: 12px; margin-top: 14px;
    padding: 14px 10px 10px 10px; background: {PANEL}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 6px; color: {MUTED}; }}

/* maydonlar */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background: {RAISED}; border: 1px solid {BORDER};
    border-radius: 8px; padding: 6px 10px; selection-background-color: {ACCENT}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{ background: {RAISED}; border: 1px solid {BORDER}; selection-background-color: {ACCENT}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid #3a4a64; background: {RAISED}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QCheckBox::indicator:disabled {{ background: {CARD}; border-color: {BORDER}; }}
QCheckBox:disabled {{ color: {FAINT}; }}

/* progress */
QProgressBar {{ border: 1px solid {BORDER}; border-radius: 8px; background: {PANEL}; text-align: center;
    color: {TEXT}; font-weight: 600; min-height: 18px; }}
QProgressBar::chunk {{ border-radius: 7px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3f6ff0, stop:1 {OK}); }}

/* jadval va ro'yxat */
QTableWidget, QListWidget {{ background: {CARD}; alternate-background-color: #172030; border: 1px solid {BORDER};
    border-radius: 10px; gridline-color: {BORDER}; selection-background-color: #2a4a8f; selection-color: white; }}
QListWidget::item {{ padding: 10px; border-radius: 8px; }}
QListWidget::item:selected {{ background: #2a4a8f; }}
QHeaderView::section {{ background: {PANEL}; color: {MUTED}; border: none; border-bottom: 1px solid {BORDER};
    padding: 8px; font-weight: 600; }}
QTableCornerButton::section {{ background: {PANEL}; border: none; }}

/* aylantirish chiziqlari */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #2c3a52; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #3b4d6b; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #2c3a52; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* holat paneli */
QStatusBar {{ background: {PANEL}; border-top: 1px solid {BORDER}; }}
QStatusBar::item {{ border: none; }}
QStatusBar QLabel {{ font-size: 13px; padding: 2px 10px; color: {MUTED}; }}
QMessageBox {{ background: {CARD}; }}
"""


def apply_dark_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    pal = QPalette()
    R = QPalette.ColorRole
    for role, col in [(R.Window, BG), (R.WindowText, TEXT), (R.Base, CARD), (R.AlternateBase, "#172030"),
                      (R.Text, TEXT), (R.Button, RAISED), (R.ButtonText, TEXT), (R.Highlight, ACCENT),
                      (R.HighlightedText, "#ffffff"), (R.ToolTipBase, RAISED), (R.ToolTipText, TEXT),
                      (R.PlaceholderText, FAINT), (R.Link, ACCENT_HI), (R.BrightText, LIP)]:
        pal.setColor(role, QColor(col))
    for role in (R.Text, R.ButtonText, R.WindowText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(FAINT))
    app.setPalette(pal)
    app.setStyleSheet(QSS)
    f = QFont("Segoe UI Variable Text", 10)
    if not f.exactMatch():
        f = QFont("Segoe UI", 10)
    app.setFont(f)
