"""Light and dark appearance.

Detailed:
    Two palettes with the same fields feed one stylesheet template, so every
    widget is styled in both themes. Screens choose a look through object
    names ("card", "primary", "navButton", ...) instead of setting colours
    themselves. Later chart code must take its colours from the same palette.
"""

from dataclasses import asdict, dataclass
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QWidget

ASSETS = Path(__file__).resolve().parent / "assets"


@dataclass(frozen=True)
class Palette:
    """Named colours of one theme."""

    background: str
    surface: str
    text: str
    muted: str
    border: str
    input_background: str
    accent: str
    accent_hover: str
    accent_text: str
    accent_soft: str
    sidebar: str
    sidebar_text: str
    sidebar_hover: str
    sidebar_active: str
    sidebar_active_text: str
    danger: str
    warning: str
    success: str


PALETTES = {
    "light": Palette(
        background="#f2f8fa", surface="#ffffff", text="#06222e", muted="#52707d",
        border="#cddfe5", input_background="#ffffff", accent="#0e7c86",
        accent_hover="#0a636b", accent_text="#ffffff", accent_soft="#e3f4f5",
        sidebar="#06222e", sidebar_text="#c4dde5", sidebar_hover="#11394a",
        sidebar_active="#0e7c86", sidebar_active_text="#ffffff",
        danger="#b3202a", warning="#9a5b00", success="#16744a",
    ),
    "dark": Palette(
        background="#0c171c", surface="#13252e", text="#e5f0f3", muted="#93aeb8",
        border="#294652", input_background="#0e1d24", accent="#2bb3bd",
        accent_hover="#52c8d0", accent_text="#04191d", accent_soft="#15383f",
        sidebar="#071116", sidebar_text="#b4ced7", sidebar_hover="#122a34",
        sidebar_active="#17565e", sidebar_active_text="#ffffff",
        danger="#ff858b", warning="#f2b54f", success="#62d49a",
    ),
}

_STYLESHEET = """
QWidget {{ font-family: "Segoe UI"; font-size: 10pt; color: {text}; }}
QDialog, QMainWindow, QWidget#page {{ background: {background}; }}
QLabel {{ background: transparent; }}
QLabel#title {{ font-size: 17pt; font-weight: 600; }}
QLabel#pageTitle {{ font-size: 14pt; font-weight: 600; }}
QLabel#muted {{ color: {muted}; }}
QLabel#error {{ color: {danger}; }}
QLabel#info {{ color: {success}; }}
QLabel#rulePassed {{ color: {success}; font-size: 9pt; }}
QLabel#rulePending {{ color: {muted}; font-size: 9pt; }}
QLabel#badge {{ background: {accent_soft}; color: {text}; border-radius: 10px; padding: 3px 10px; }}

QFrame#card {{ background: {surface}; border: 1px solid {border}; border-radius: 10px; }}
QFrame#tile {{ background: {surface}; border: 1px solid {border}; border-radius: 8px; }}
QLabel#tileValue {{ font-size: 20pt; font-weight: 600; }}
QLabel#tileLabel {{ color: {muted}; font-size: 9pt; }}
QLabel#sectionTitle {{ font-size: 11pt; font-weight: 600; }}
QPushButton#small {{ padding: 3px 10px; min-height: 14px; font-size: 9pt; }}
QListWidget {{
    background: {surface}; border: 1px solid {border}; border-radius: 6px; padding: 4px;
}}
QListWidget::item {{ padding: 8px 10px; border-radius: 4px; }}
QListWidget::item:selected {{ background: {accent}; color: {accent_text}; }}
QFrame#header {{ background: {surface}; border: none; border-bottom: 1px solid {border}; }}

QLineEdit {{
    background: {input_background}; border: 1px solid {border}; border-radius: 6px;
    padding: 7px 9px; selection-background-color: {accent}; selection-color: {accent_text};
    min-height: 18px;
}}
QLineEdit:focus {{ border: 1px solid {accent}; }}

QPushButton {{
    background: {surface}; border: 1px solid {border}; border-radius: 6px; padding: 7px 14px;
    min-height: 18px;
}}
QPushButton:hover, QPushButton:focus {{ border-color: {accent}; }}
QPushButton:disabled {{ color: {muted}; }}
QPushButton#primary {{
    background: {accent}; color: {accent_text}; border: 1px solid {accent}; font-weight: 600;
}}
QPushButton#primary:hover {{ background: {accent_hover}; border-color: {accent_hover}; }}
QPushButton#primary:focus {{ border: 2px solid {text}; }}
QPushButton#link {{ background: transparent; border: 1px solid transparent; color: {accent}; }}
QPushButton#link:hover, QPushButton#link:focus {{ border-color: {border}; }}

QFrame#sidebar {{ background: {sidebar}; border: none; }}
QLabel#brand {{ color: {sidebar_active_text}; font-size: 15pt; font-weight: 700; }}
QLabel#brandDetail {{ color: {sidebar_text}; font-size: 8.5pt; }}
QPushButton#navButton {{
    background: transparent; color: {sidebar_text}; border: 1px solid transparent;
    border-radius: 6px; text-align: left; padding: 9px 12px;
}}
QPushButton#navButton[compact="true"] {{ padding: 5px 10px; }}
QPushButton#navButton:hover {{ background: {sidebar_hover}; }}
QPushButton#navButton:focus {{ border-color: {sidebar_text}; }}
QPushButton#navButton:checked {{
    background: {sidebar_active}; color: {sidebar_active_text}; font-weight: 600;
}}

QProgressBar {{ background: {border}; border: none; border-radius: 3px; }}
QProgressBar::chunk {{ border-radius: 3px; background: {danger}; }}
QProgressBar[level="2"]::chunk {{ background: {warning}; }}
QProgressBar[level="3"]::chunk, QProgressBar[level="4"]::chunk {{ background: {success}; }}

QComboBox {{
    background: {input_background}; border: 1px solid {border}; border-radius: 6px;
    padding: 6px 9px; min-height: 20px;
}}
QComboBox:focus {{ border: 1px solid {accent}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url("{arrow_image}"); width: 12px; height: 8px; }}
QComboBox QLineEdit {{ background: transparent; border: none; padding: 0; min-height: 0; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QComboBox QAbstractItemView, QAbstractItemView#completerPopup {{
    background: {surface}; color: {text}; border: 1px solid {border};
    selection-background-color: {accent}; selection-color: {accent_text};
}}
QCheckBox {{ spacing: 8px; }}
QTableView::indicator {{ width: 18px; height: 18px; }}
QTableView::indicator:unchecked {{ image: url("{check_off_image}"); }}
QTableView::indicator:checked {{ image: url("{check_on_image}"); }}
QTableView::indicator:checked:disabled {{ image: url("{check_disabled_image}"); }}
QPlainTextEdit {{
    background: {input_background}; border: 1px solid {border}; border-radius: 6px; padding: 6px;
}}

QTableView {{
    background: {surface}; alternate-background-color: {background}; border: 1px solid {border};
    border-radius: 6px; selection-background-color: {accent}; selection-color: {accent_text};
}}
QTableView::item {{ padding: 0 6px; }}
QHeaderView::section {{
    background: {accent_soft}; color: {text}; border: none; border-bottom: 1px solid {border};
    padding: 7px 6px; font-weight: 600;
}}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle {{ background: {border}; border-radius: 4px; min-height: 28px; min-width: 28px; }}
QScrollBar::handle:hover {{ background: {muted}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QTabWidget::pane {{ border: none; }}
QTabBar::tab {{
    background: transparent; color: {muted}; padding: 8px 18px; border: none;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{ color: {text}; border-bottom: 2px solid {accent}; font-weight: 600; }}

QStatusBar {{ background: {surface}; color: {muted}; border-top: 1px solid {border}; }}
QToolTip {{ background: {surface}; color: {text}; border: 1px solid {border}; }}
"""


def build_stylesheet(theme: str) -> str:
    """Summary: The Qt stylesheet of a theme.

    Args:
        theme: "light" or "dark".
    """
    return _STYLESHEET.format(
        **asdict(PALETTES[theme]),
        arrow_image=arrow_image(theme).as_posix(),
        check_off_image=asset_image("check_off", theme).as_posix(),
        check_on_image=asset_image("check_on", theme).as_posix(),
        check_disabled_image=asset_image("check_disabled", theme).as_posix(),
    )


def asset_image(name: str, theme: str) -> Path:
    """Summary: An image of the theme: drop-down arrow, or a check box state."""
    return ASSETS / f"{name}_{theme}.svg"


def arrow_image(theme: str) -> Path:
    """Summary: The drop-down arrow drawn in the theme's colour."""
    return asset_image("chevron", theme)


def _qt_palette(colors: Palette) -> QPalette:
    """Summary: Colour the parts Qt draws itself (message boxes, placeholders)."""
    palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: colors.background,
        QPalette.ColorRole.WindowText: colors.text,
        QPalette.ColorRole.Base: colors.input_background,
        QPalette.ColorRole.AlternateBase: colors.surface,
        QPalette.ColorRole.Text: colors.text,
        QPalette.ColorRole.Button: colors.surface,
        QPalette.ColorRole.ButtonText: colors.text,
        QPalette.ColorRole.Highlight: colors.accent,
        QPalette.ColorRole.HighlightedText: colors.accent_text,
        QPalette.ColorRole.PlaceholderText: colors.muted,
        QPalette.ColorRole.ToolTipBase: colors.surface,
        QPalette.ColorRole.ToolTipText: colors.text,
    }
    for role, color in roles.items():
        palette.setColor(role, QColor(color))
    return palette


def refresh_style(widget: QWidget) -> None:
    """Summary: Re-apply the stylesheet after an object name or property changed."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class ThemeManager(QObject):
    """Applies a theme to the whole application and switches between them."""

    theme_changed = Signal(str)

    def __init__(self, application: QApplication, theme: str = "light") -> None:
        super().__init__()
        self._application = application
        self._theme = theme if theme in PALETTES else "light"
        application.setStyle("Fusion")  # draws the same on every Windows version
        self._apply()

    @property
    def theme(self) -> str:
        """Name of the active theme."""
        return self._theme

    def toggle(self) -> str:
        """Summary: Switch light <-> dark.

        Returns:
            The new theme name.
        """
        self._theme = "dark" if self._theme == "light" else "light"
        self._apply()
        self.theme_changed.emit(self._theme)
        return self._theme

    def _apply(self) -> None:
        self._application.setPalette(_qt_palette(PALETTES[self._theme]))
        self._application.setStyleSheet(build_stylesheet(self._theme))


def theme_button_text(theme: str) -> str:
    """Summary: Label of the button that switches away from the given theme."""
    return "Dark mode" if theme == "light" else "Light mode"
