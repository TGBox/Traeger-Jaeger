"""Light and dark QSS themes."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication

THEME_LIGHT = "hell"
THEME_DARK = "dunkel"

_COLORS = {
    THEME_LIGHT: {
        "bg": "#f5f6f8",
        "base": "#ffffff",
        "alt": "#eef1f5",
        "text": "#1b1f24",
        "muted": "#5a6270",
        "border": "#c5cbd3",
        "accent": "#0b5cad",
        "accent_text": "#ffffff",
    },
    THEME_DARK: {
        "bg": "#1e2228",
        "base": "#262b33",
        "alt": "#2d333c",
        "text": "#e8ebef",
        "muted": "#a3abb8",
        "border": "#444c58",
        "accent": "#4c9be8",
        "accent_text": "#0d1117",
    },
}

_QSS = """
QWidget {{ background: {bg}; color: {text}; }}
QLineEdit, QComboBox, QDateEdit, QPlainTextEdit, QTableView {{
    background: {base}; border: 1px solid {border}; border-radius: 3px; padding: 3px;
    selection-background-color: {accent}; selection-color: {accent_text};
}}
QTableView {{ alternate-background-color: {alt}; gridline-color: {border}; }}
QHeaderView::section {{
    background: {alt}; color: {text}; border: 0; border-right: 1px solid {border};
    border-bottom: 1px solid {border}; padding: 4px;
}}
QGroupBox {{ border: 1px solid {border}; border-radius: 4px; margin-top: 12px; padding-top: 6px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 8px; color: {muted}; }}
QPushButton {{
    background: {alt}; border: 1px solid {border}; border-radius: 3px; padding: 5px 12px;
}}
QPushButton:hover {{ border-color: {accent}; }}
QPushButton:disabled {{ color: {muted}; }}
QPushButton#primary {{ background: {accent}; color: {accent_text}; border-color: {accent}; }}
QCheckBox:disabled, QLabel:disabled {{ color: {muted}; }}
QProgressBar {{ border: 1px solid {border}; border-radius: 3px; background: {base}; }}
QProgressBar::chunk {{ background: {accent}; }}
QMenuBar, QMenu, QStatusBar {{ background: {bg}; color: {text}; }}
QMenu::item:selected, QMenuBar::item:selected {{ background: {accent}; color: {accent_text}; }}
"""


def apply_theme(app: QApplication, theme: str) -> None:
    colors = _COLORS.get(theme, _COLORS[THEME_LIGHT])
    app.setStyleSheet(_QSS.format(**colors))
