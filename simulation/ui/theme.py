"""Qt palette, system font resolution, icons and standard widget styles."""

from functools import lru_cache

import qtawesome as qta
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPalette
from PySide6.QtWidgets import QApplication

from simulation.ui.design import T


@lru_cache(maxsize=256)
def icon(name: str, color: str = T.secondary) -> QIcon:
    return qta.icon(
        "mdi6." + name, color=color, color_disabled=T.disabled, color_active=color
    )


def family(mono=False) -> str:
    fonts = QFontDatabase.families()
    options = (
        (T.mono, "Consolas", "DejaVu Sans Mono")
        if mono
        else (T.sans, "Segoe UI", "Inter", "DejaVu Sans")
    )
    fallback = QFontDatabase.FixedFont if mono else QFontDatabase.GeneralFont
    return next(
        (x for x in options if x in fonts), QFontDatabase.systemFont(fallback).family()
    )


def font(mono=False, size=T.body, bold=False):
    f = QFont(family(mono))
    f.setPixelSize(size)
    if bold:
        f.setWeight(QFont.Weight.DemiBold)
    return f


def apply_theme(app: QApplication):
    if app.property("miniTheme"):
        return
    app.setProperty("miniTheme", True)
    app.setStyle("Fusion")
    app.setFont(font())
    palette = QPalette()
    for role, value in {
        "Window": T.background,
        "WindowText": T.text,
        "Base": T.surface,
        "AlternateBase": T.raised,
        "ToolTipBase": T.raised,
        "ToolTipText": T.text,
        "Text": T.text,
        "PlaceholderText": T.muted,
        "Button": T.raised,
        "ButtonText": T.text,
        "Highlight": T.selected,
        "HighlightedText": T.text,
        "Light": T.edge,
        "Dark": T.background,
        "Mid": T.border,
        "Link": T.info,
    }.items():
        palette.setColor(getattr(QPalette, role), QColor(value))
    for role in (QPalette.ButtonText, QPalette.Text, QPalette.WindowText):
        palette.setColor(QPalette.Disabled, role, QColor(T.disabled))
    app.setPalette(palette)
    app.setStyleSheet(stylesheet())


def stylesheet():
    u = T.unit
    return f"""
    QWidget {{color:{T.text}; font-family:"{family()}"; font-size:{T.body}px;}}
    QMainWindow, QStackedWidget, QDialog, QScrollArea, QScrollArea > QWidget > QWidget {{
      background:{T.background}; border:none; }}
    QFrame[panel="true"], QWidget#rail, QWidget#bar, QStatusBar {{
      background:{T.surface};border:1px solid {T.border};border-radius:{T.radius}px; }}
    QWidget#bar {{border-width:0 0 1px 0;}}
    QWidget#rail {{border-width:0 1px 0 0;}}
    QStatusBar {{border-width:1px 0 0 0;}}
    QStatusBar::item {{border:none;}}
    QLabel {{background:transparent; border:none;}}
    QLabel[kind="title"] {{font-size:{T.heading}px;font-weight:{T.strong};}}
    QLabel[kind="brand"] {{font-size:{T.gutter}px; font-weight:700; letter-spacing:1px;}}
    QLabel[kind="caption"] {{font-size:{T.caption}px; font-weight:{T.strong}; color:{T.muted};letter-spacing:1.2px;}}
    QLabel[kind="heading"] {{font-size:{T.body + 1}px;font-weight:{T.strong};}}
    QLabel[kind="secondary"] {{color:{T.secondary};font-size:{T.small}px;}}
    QLabel[kind="mono"], QLineEdit[mono="true"],QPlainTextEdit {{
      font-family:"{family(True)}";font-size:{T.small}px; }}
    QLabel[kind="readout"] {{font-family:"{family(True)}";font-size:{T.body + 1}px;font-weight:{T.strong};}}
    QLabel[kind="metric"] {{font-family:"{family(True)}";font-size:{T.heading}px;}}
    QLabel[tone="good"] {{color:{T.success};}}
    QLabel[tone="warn"] {{color:{T.warning};}}
    QLabel[tone="bad"] {{color:{T.error};}}
    QLabel[tone="info"] {{color:{T.info};}}
    QLabel[tone="soft"] {{color:{T.muted};}}
    QPushButton,QToolButton,QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox {{
      background:{T.raised};border:1px solid {T.edge};border-radius:{T.radius}px;
      padding:0 {2 * u}px;min-height:{T.control - 2}px;}}
    QLineEdit, QComboBox, QSpinBox {{background:{T.background};selection-background-color:{T.selected};}}
    QComboBox {{padding-right:{T.gutter}px;}}

    QPushButton:hover,QToolButton:hover,QComboBox:hover,QSpinBox:hover,QLineEdit:hover {{
      border-color:{T.muted};background:{T.selected};}}
    QPushButton:pressed,QToolButton:pressed,QPushButton:checked,QToolButton:checked {{
      background:{T.selected};border-color:{T.accent};color:{T.accent};}}
    QPushButton[kind="primary"] {{background:{T.accent}; color:{T.background};font-weight:{T.strong};border-color:{T.accent};}}
    QPushButton[kind="primary"]:hover {{background:{T.text};}}
    QPushButton[kind="primary"]:pressed {{background:{T.secondary};}}
    QPushButton[kind="danger"] {{color:{T.error};}}
    QPushButton[kind="danger"]:hover {{border-color:{T.error};}}
    QPushButton[kind="nav"] {{text-align:left;background:transparent;color:{T.secondary};border:1px solid transparent;
      min-height:{T.control + u}px;padding-left:{T.inset}px;}}
    QPushButton[kind="nav"]:hover {{background:{T.raised};color:{T.text};}}
    QPushButton[kind="nav"]:checked {{background:{T.selected};color:{T.accent};font-weight:{T.strong};}}
    QPushButton:disabled,QPushButton[kind="primary"]:disabled,QPushButton[kind="danger"]:disabled,
    QToolButton:disabled,QComboBox:disabled,QSpinBox:disabled,QLineEdit:disabled,QCheckBox:disabled {{
      background:{T.surface};color:{T.disabled};border-color:{T.border};}}
    QTreeView,QListView,QTableView,QTextBrowser,QPlainTextEdit {{background:{T.surface};
      border:1px solid {T.border};border-radius:{T.radius}px; selection-background-color:{T.selected};
      selection-color:{T.text};outline:0;}}
    QTreeView::item,QListView::item {{padding:{u}px;}}
    QTableView {{gridline-color:{T.border};}}
    QTableView::indicator:unchecked {{border:1px solid {T.muted};border-radius:2px;background:{T.background};}}
    QTableView::indicator:unchecked:hover {{border-color:{T.accent};background:{T.raised};}}
    QTableView::item {{border-bottom:1px solid {T.border};padding:0 {u}px;}}
    QTableView::item:hover,QTreeView::item:hover,QListView::item:hover {{background:{T.raised};}}
    QTableView::item:selected,QTreeView::item:selected,QListView::item:selected {{background:{T.selected};}}
    QHeaderView {{background:{T.raised};}}
    QHeaderView::section,QTableCornerButton::section {{
      background:{T.raised};color:{T.secondary};font-size:{T.small}px;font-weight:{T.strong};
      padding:0 {2 * u}px;border:none;}}
    QTabWidget::pane {{border:0;}}
    QTabBar::tab {{background:transparent;color:{T.secondary};padding:{2 * u}px {2 * u}px;border-bottom:2px solid {T.border};}}
    QTabBar::tab:selected {{color:{T.accent};border-bottom-color:{T.accent};}}
    QTabBar::tab:hover,QMenu::item:selected {{background:{T.selected};}}
    QProgressBar {{background:{T.raised};border:0;min-height:{u * 2}px;}}
    QProgressBar::chunk {{background:{T.info};}}
    QSplitter::handle {{background:{T.border};}}
    QSplitter::handle:hover {{background:{T.accent};}}
    QStatusBar, QStatusBar QLabel {{font-size:{T.small}px;color:{T.secondary};}}
    QMenu,QToolTip {{border:1px solid {T.edge};background:{T.raised};color:{T.text};padding:{u}px;}}
    QMenu::item {{padding:{2 * u}px {4 * u}px;}}
    QDockWidget::title {{background:{T.raised};color:{T.secondary};padding:{u}px;}}
    QSlider::groove:horizontal {{background:{T.edge}; height:{u}px;}}
    QSlider::sub-page:horizontal {{background:{T.accent};}}
    QSlider::handle:horizontal {{background:{T.accent};width:{3 * u}px;margin:-{u + 1}px 0;border-radius:{T.radius}px;}}
    QComboBox:focus,QPushButton:focus,QPushButton[kind]:focus,QLineEdit:focus,QSpinBox:focus,
    QToolButton:focus,QTableView:focus,QListView:focus,QTreeView:focus,QPlainTextEdit:focus {{border:1px solid {T.focus};}}
    QCheckBox:focus,QSlider:focus,QTabBar::tab:focus {{background:{T.selected};color:{T.focus};}}
    QLineEdit[invalid="true"],QComboBox[invalid="true"] {{border:1px solid {T.error};}}
    """
