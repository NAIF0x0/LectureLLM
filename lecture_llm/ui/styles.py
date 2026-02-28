"""Global QSS stylesheet and theme helpers for Lecture LLM."""

from __future__ import annotations

# Status colours used throughout the UI
STATUS_COLORS: dict[str, str] = {
    "DRAFT":      "#888888",
    "RECORDING":  "#e74c3c",
    "PROCESSING": "#f39c12",
    "READY":      "#27ae60",
    "ARCHIVED":   "#555577",
}

ACCENT   = "#569cd6"    # VS Code blue
BG_DARK  = "#1e1e1e"
BG_MID   = "#252526"
BG_PANEL = "#2d2d30"
TEXT     = "#d4d4d4"
TEXT_DIM = "#858585"
BORDER   = "#3c3c3c"

QSS = f"""
/* ── Base ──────────────────────────────────────────────── */
QWidget {{
    background-color: {BG_DARK};
    color: {TEXT};
    font-family: "Segoe UI", "SF Pro Text", sans-serif;
    font-size: 13px;
}}

/* ── Toolbar ────────────────────────────────────────────── */
QToolBar {{
    background-color: {BG_MID};
    border-bottom: 1px solid {BORDER};
    spacing: 4px;
    padding: 3px 6px;
}}

QToolBar QToolButton {{
    background-color: transparent;
    color: {TEXT};
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 4px 10px;
}}
QToolBar QToolButton:hover {{
    background-color: {BG_PANEL};
    border-color: {BORDER};
}}
QToolBar QToolButton:pressed {{
    background-color: #3c3c3c;
}}
QToolBar QToolButton:disabled {{
    color: {TEXT_DIM};
}}

/* ── Separator ──────────────────────────────────────────── */
QToolBar::separator {{
    background-color: {BORDER};
    width: 1px;
    margin: 4px 4px;
}}

/* ── ComboBox ───────────────────────────────────────────── */
QComboBox {{
    background-color: {BG_PANEL};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 3px 8px;
    color: {TEXT};
}}
QComboBox:hover {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox QAbstractItemView {{
    background-color: {BG_PANEL};
    border: 1px solid {BORDER};
    selection-background-color: {ACCENT};
    selection-color: #ffffff;
    outline: none;
}}

/* ── List Widget ────────────────────────────────────────── */
QListWidget {{
    background-color: {BG_PANEL};
    border: 1px solid {BORDER};
    border-radius: 4px;
    outline: none;
}}
QListWidget::item {{
    padding: 6px 8px;
    border-bottom: 1px solid {BORDER};
}}
QListWidget::item:selected {{
    background-color: #094771;
    color: #ffffff;
}}
QListWidget::item:hover:!selected {{
    background-color: #2a2d2e;
}}

/* ── Tab Widget ─────────────────────────────────────────── */
QTabWidget::pane {{
    border: 1px solid {BORDER};
    border-top: none;
    background-color: {BG_DARK};
}}
QTabBar::tab {{
    background-color: {BG_MID};
    color: {TEXT_DIM};
    border: 1px solid {BORDER};
    border-bottom: none;
    border-radius: 4px 4px 0 0;
    padding: 6px 16px;
    margin-right: 2px;
}}
QTabBar::tab:selected {{
    background-color: {BG_DARK};
    color: {TEXT};
    border-bottom: 2px solid {ACCENT};
}}
QTabBar::tab:hover:!selected {{
    background-color: {BG_PANEL};
    color: {TEXT};
}}

/* ── Plain Text Edit ────────────────────────────────────── */
QPlainTextEdit {{
    background-color: {BG_PANEL};
    border: 1px solid {BORDER};
    border-radius: 4px;
    color: {TEXT};
    selection-background-color: #264f78;
}}

/* ── Line Edit ──────────────────────────────────────────── */
QLineEdit {{
    background-color: {BG_PANEL};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 5px 8px;
    color: {TEXT};
}}
QLineEdit:focus {{ border-color: {ACCENT}; }}

/* ── Push Button ────────────────────────────────────────── */
QPushButton {{
    background-color: {ACCENT};
    color: #ffffff;
    border: none;
    border-radius: 4px;
    padding: 5px 14px;
    font-weight: 600;
}}
QPushButton:hover {{ background-color: #6aaddf; }}
QPushButton:pressed {{ background-color: #4a87be; }}
QPushButton:disabled {{
    background-color: #3c3c3c;
    color: {TEXT_DIM};
}}

/* ── CheckBox ───────────────────────────────────────────── */
QCheckBox {{
    color: {TEXT};
    spacing: 6px;
}}
QCheckBox::indicator {{
    width: 14px; height: 14px;
    border: 1px solid {BORDER};
    border-radius: 3px;
    background-color: {BG_PANEL};
}}
QCheckBox::indicator:checked {{
    background-color: {ACCENT};
    border-color: {ACCENT};
}}

/* ── SpinBox ────────────────────────────────────────────── */
QSpinBox {{
    background-color: {BG_PANEL};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 3px 6px;
    color: {TEXT};
}}
QSpinBox:focus {{ border-color: {ACCENT}; }}
QSpinBox::up-button, QSpinBox::down-button {{
    background-color: {BG_MID};
    border: none;
    width: 16px;
}}

/* ── Splitter ───────────────────────────────────────────── */
QSplitter::handle {{
    background-color: {BORDER};
    width: 2px;
}}

/* ── Status Bar ─────────────────────────────────────────── */
QStatusBar {{
    background-color: {BG_MID};
    border-top: 1px solid {BORDER};
    color: {TEXT_DIM};
    font-size: 12px;
}}

/* ── Scroll Bar ─────────────────────────────────────────── */
QScrollBar:vertical {{
    background: {BG_DARK};
    width: 8px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: #555555;
    border-radius: 4px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{ background: #777777; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}

QScrollBar:horizontal {{
    background: {BG_DARK};
    height: 8px;
    margin: 0;
}}
QScrollBar::handle:horizontal {{
    background: #555555;
    border-radius: 4px;
    min-width: 24px;
}}
QScrollBar::handle:horizontal:hover {{ background: #777777; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

/* ── Label ──────────────────────────────────────────────── */
QLabel {{ color: {TEXT}; }}

/* ── Dialog ─────────────────────────────────────────────── */
QDialog {{ background-color: {BG_MID}; }}

/* ── Menu ───────────────────────────────────────────────── */
QMenu {{
    background-color: {BG_PANEL};
    border: 1px solid {BORDER};
    color: {TEXT};
}}
QMenu::item {{
    padding: 5px 24px 5px 12px;
}}
QMenu::item:selected {{
    background-color: {ACCENT};
    color: #ffffff;
}}
QMenu::separator {{
    height: 1px;
    background: {BORDER};
    margin: 3px 8px;
}}
"""


def apply_stylesheet(app) -> None:
    """Apply the global QSS stylesheet to *app* (a QApplication instance)."""
    app.setStyleSheet(QSS)
