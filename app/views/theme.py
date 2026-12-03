"""Light and dark appearance: design tokens, the stylesheet and the font.

Detailed:
    Two palettes with the same fields feed one stylesheet template, so every
    widget is styled in both themes. Screens choose a look through object names
    ("card", "primary", "danger", "navButton", ...) instead of setting colours
    themselves.

    The design follows a small set of tokens:
      * colours: neutral surfaces, a teal accent scale and danger / warning /
        success / info colours, each with a soft background for pills and toasts;
        every text colour meets WCAG AA on its background (tests/unit/test_contrast.py);
      * spacing 4 / 8 / 12 / 16 / 24 / 32 px; radius 8 px for controls, 12 px for
        cards, 999 px for pills;
      * type: Inter (bundled, SIL Open Font License) 12 / 13 / 14 / 16 / 20 / 24 /
        30 px, weights 400 / 500 / 600 / 700, falling back to Segoe UI.

    Button roles: primary (teal fill, one per screen), secondary (the default
    outline button), ghost (text only), link, danger (red fill, only to confirm a
    destructive action) and small.
"""

from dataclasses import asdict, dataclass
from pathlib import Path

from PySide6.QtCore import QByteArray, QObject, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QWidget

ASSETS = Path(__file__).resolve().parent / "assets"
FONTS = ASSETS / "fonts"
ICONS = ASSETS / "icons"
FONT_FILES = ("Inter-Regular.ttf", "Inter-Medium.ttf", "Inter-SemiBold.ttf", "Inter-Bold.ttf")
FONT_FAMILY = "Inter"
FALLBACK_FAMILIES = ("Segoe UI Variable Text", "Segoe UI")
BODY_SIZE_PX = 14

# Spacing and radius tokens, for code that lays widgets out.
SPACE = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24, "xxl": 32}
RADIUS = {"control": 8, "card": 12, "pill": 999}


@dataclass(frozen=True)
class Palette:
    """Named colours of one theme."""

    background: str            # the app behind the cards
    surface: str               # cards, tables, inputs' surroundings
    surface_raised: str        # menus, popovers, toasts
    surface_hover: str         # hover on neutral buttons and rows
    text: str
    muted: str                 # secondary text
    border: str                # quiet dividers and card outlines
    border_strong: str         # input and button outlines (3:1 against the surface)
    input_background: str
    accent: str
    accent_hover: str
    accent_pressed: str
    accent_text: str           # text on the accent fill
    accent_soft: str           # selected rows, active navigation, badges
    accent_soft_text: str      # text on accent_soft
    sidebar: str
    sidebar_border: str
    sidebar_text: str
    sidebar_heading: str
    sidebar_hover: str
    sidebar_active: str
    sidebar_active_text: str
    danger: str
    danger_hover: str
    danger_text: str           # text on the danger fill
    danger_soft: str
    danger_soft_text: str
    warning: str
    warning_soft: str
    warning_soft_text: str
    success: str
    success_soft: str
    success_soft_text: str
    info: str
    info_soft: str
    info_soft_text: str
    focus: str                 # keyboard focus ring
    table_header: str
    panel: str                 # brand panel of the sign-in screens
    panel_text: str            # text on that panel


PALETTES = {
    "light": Palette(
        background="#f5f7f8", surface="#ffffff", surface_raised="#ffffff",
        surface_hover="#f0f4f5", text="#0f1a1f", muted="#56656c", border="#e2e8eb",
        border_strong="#85939a", input_background="#ffffff",
        accent="#0e7c86", accent_hover="#0b6870", accent_pressed="#095860",
        accent_text="#ffffff", accent_soft="#e6f4f5", accent_soft_text="#0b6870",
        sidebar="#ffffff", sidebar_border="#e2e8eb", sidebar_text="#3d4b51",
        sidebar_heading="#56656c", sidebar_hover="#f0f4f5", sidebar_active="#e6f4f5",
        sidebar_active_text="#0b6870",
        danger="#c62828", danger_hover="#a61f1f", danger_text="#ffffff",
        danger_soft="#fdecec", danger_soft_text="#a61f1f",
        warning="#b45309", warning_soft="#fef3e2", warning_soft_text="#92400e",
        success="#15803d", success_soft="#e7f6ec", success_soft_text="#166534",
        info="#1d4ed8", info_soft="#e8eefd", info_soft_text="#1e40af",
        focus="#0e7c86", table_header="#f8fafb", panel="#0b6870", panel_text="#ffffff",
    ),
    "dark": Palette(
        background="#0b1215", surface="#121c20", surface_raised="#18252a",
        surface_hover="#1a282e", text="#e6eef0", muted="#97a8ae", border="#25343a",
        border_strong="#6b7d84", input_background="#0f181b",
        accent="#2bb3bd", accent_hover="#4cc4cc", accent_pressed="#1e9aa3",
        accent_text="#04191d", accent_soft="#12343a", accent_soft_text="#7fd8de",
        sidebar="#0e171b", sidebar_border="#1d2a30", sidebar_text="#b7c5ca",
        sidebar_heading="#8b9ca2", sidebar_hover="#16242a", sidebar_active="#12343a",
        sidebar_active_text="#7fd8de",
        danger="#f87171", danger_hover="#fb8e8e", danger_text="#2a0a0a",
        danger_soft="#3a1517", danger_soft_text="#fca5a5",
        warning="#fbbf24", warning_soft="#3a2a0b", warning_soft_text="#fcd34d",
        success="#4ade80", success_soft="#0f2e1c", success_soft_text="#86efac",
        info="#60a5fa", info_soft="#10233f", info_soft_text="#93c5fd",
        focus="#2bb3bd", table_header="#152126", panel="#0f3a41", panel_text="#e0f4f5",
    ),
}

_STYLESHEET = """
QWidget {{ font-family: "{font_family}"; font-size: 14px; color: {text}; }}
QDialog, QMainWindow, QWidget#page {{ background: {background}; }}
QLabel {{ background: transparent; }}

/* ---- Type ---- */
QLabel#title {{ font-size: 24px; font-weight: 600; }}
QLabel#pageTitle {{ font-size: 20px; font-weight: 600; }}
QLabel#sectionTitle {{ font-size: 16px; font-weight: 600; }}
QLabel#muted {{ color: {muted}; }}
QLabel#caption {{ color: {muted}; font-size: 12px; }}
QLabel#error {{ color: {danger}; }}
QLabel#info {{ color: {success}; }}
QLabel#rulePassed {{ color: {success}; font-size: 12px; }}
QLabel#rulePending {{ color: {muted}; font-size: 12px; }}

QLabel#fieldLabel {{ font-size: 13px; font-weight: 500; }}

/* ---- Sign-in screens ---- */
QFrame#brandPanel {{ background: {panel}; border: none; }}
QLabel#panelTitle {{ color: {panel_text}; font-size: 30px; font-weight: 700; }}
QLabel#panelText {{ color: {panel_text}; font-size: 14px; }}
QLabel#panelPlace {{ color: {panel_text}; font-size: 16px; font-weight: 600; }}
QPushButton#infoButton {{
    border-radius: 11px; min-width: 20px; max-width: 20px; min-height: 20px; max-height: 20px;
    padding: 0; font-size: 13px; font-weight: 600; color: {muted};
}}
QPushButton#infoButton:focus {{ border: 2px solid {focus}; padding: 0; }}

/* ---- Pills ---- */
QLabel#badge {{
    background: {accent_soft}; color: {accent_soft_text}; border-radius: 10px;
    padding: 2px 10px; font-size: 12px; font-weight: 600;
}}
QLabel#pillSuccess {{ background: {success_soft}; color: {success_soft_text}; border-radius: 10px; padding: 2px 10px; font-size: 12px; font-weight: 600; }}
QLabel#pillWarning {{ background: {warning_soft}; color: {warning_soft_text}; border-radius: 10px; padding: 2px 10px; font-size: 12px; font-weight: 600; }}
QLabel#pillDanger {{ background: {danger_soft}; color: {danger_soft_text}; border-radius: 10px; padding: 2px 10px; font-size: 12px; font-weight: 600; }}
QLabel#pillInfo {{ background: {info_soft}; color: {info_soft_text}; border-radius: 10px; padding: 2px 10px; font-size: 12px; font-weight: 600; }}

QLabel#badge[rail="true"] {{ padding: 0 5px; font-size: 11px; }}

/* ---- Toasts and form banners ---- */
QFrame#toast {{ background: {surface_raised}; border: 1px solid {border}; border-left: 4px solid {success}; border-radius: 8px; }}
QFrame#toast[kind="info"] {{ border-left-color: {info}; }}
QFrame#toast[kind="warning"] {{ border-left-color: {warning}; }}
QFrame#toast[kind="error"] {{ border-left-color: {danger}; }}
QLabel#toastText {{ color: {text}; }}
QPushButton#toastClose {{ background: transparent; border: 1px solid transparent; color: {muted}; padding: 0 6px; min-height: 22px; font-size: 18px; }}
QPushButton#toastClose:hover {{ color: {text}; background: {surface_hover}; }}
QPushButton#toastClose:focus {{ border: 1px solid {focus}; padding: 0 6px; }}
QLabel#error[banner="true"] {{ background: {danger_soft}; color: {danger_soft_text}; border-radius: 8px; }}
QLabel#info[banner="true"] {{ background: {success_soft}; color: {success_soft_text}; border-radius: 8px; }}
QLabel#fieldError {{ color: {danger}; font-size: 12px; }}

/* ---- Empty lists ---- */
QLabel#emptyTitle {{ font-size: 16px; font-weight: 600; color: {text}; }}

/* ---- Surfaces ---- */
QFrame#card {{ background: {surface}; border: 1px solid {border}; border-radius: 12px; }}
QFrame#tile {{ background: {surface}; border: 1px solid {border}; border-radius: 12px; }}
QFrame#raised {{ background: {surface_raised}; border: 1px solid {border}; border-radius: 12px; }}
QLabel#tileValue {{ font-size: 30px; font-weight: 600; }}
QLabel#tileLabel {{ color: {muted}; font-size: 13px; font-weight: 500; }}
QFrame#sidePanel {{ background: {surface}; border: 1px solid {border}; border-radius: 12px; }}
QFrame#header {{ background: {surface}; border: none; border-bottom: 1px solid {border}; }}

/* ---- Inputs ---- */
QLineEdit, QPlainTextEdit {{
    background: {input_background}; border: 1px solid {border_strong}; border-radius: 8px;
    padding: 7px 11px; selection-background-color: {accent}; selection-color: {accent_text};
    min-height: 20px;
}}
QLineEdit:focus, QPlainTextEdit:focus {{ border: 2px solid {focus}; padding: 6px 10px; }}
QLineEdit:disabled {{ color: {muted}; background: {background}; }}
/* The icons inside a field (calendar, clear) are not ordinary buttons. */
QLineEdit QToolButton, QLineEdit QToolButton:hover, QLineEdit QToolButton:focus {{
    background: transparent; border: none; padding: 0; min-height: 0;
}}
QLineEdit[invalid="true"] {{ border: 2px solid {danger}; padding: 6px 10px; }}
QComboBox {{
    background: {input_background}; border: 1px solid {border_strong}; border-radius: 8px;
    padding: 7px 11px; min-height: 20px;
}}
QComboBox:focus {{ border: 2px solid {focus}; padding: 6px 10px; }}
QComboBox[invalid="true"] {{ border: 2px solid {danger}; padding: 6px 10px; }}
QComboBox::drop-down {{ border: none; width: 28px; }}
QComboBox::down-arrow {{ image: url("{arrow_image}"); width: 12px; height: 8px; }}
QComboBox QLineEdit {{ background: transparent; border: none; padding: 0; min-height: 0; }}
QComboBox QAbstractItemView, QAbstractItemView#completerPopup {{
    background: {surface_raised}; color: {text}; border: 1px solid {border}; padding: 4px;
    selection-background-color: {accent_soft}; selection-color: {accent_soft_text}; outline: none;
}}
QCheckBox {{ spacing: 8px; }}
QDateEdit {{
    background: {input_background}; border: 1px solid {border_strong}; border-radius: 8px;
    padding: 6px 10px; min-height: 20px;
}}
QDateEdit:focus {{ border: 2px solid {focus}; padding: 5px 9px; }}

/* ---- Buttons ---- */
QPushButton, QToolButton {{
    background: {surface}; color: {text}; border: 1px solid {border_strong}; border-radius: 8px;
    padding: 7px 14px; min-height: 20px; font-weight: 500;
}}
QPushButton:hover, QToolButton:hover {{ background: {surface_hover}; }}
QPushButton:focus, QToolButton:focus {{ border: 2px solid {focus}; padding: 6px 13px; }}
QPushButton:disabled, QToolButton:disabled {{ color: {muted}; border-color: {border}; background: {surface}; }}
QPushButton#primary {{
    background: {accent}; color: {accent_text}; border: 1px solid {accent}; font-weight: 600;
}}
QPushButton#primary:hover {{ background: {accent_hover}; border-color: {accent_hover}; }}
QPushButton#primary:pressed {{ background: {accent_pressed}; }}
QPushButton#primary:focus {{ border: 2px solid {text}; padding: 6px 13px; }}
QPushButton#primary:disabled {{ background: {border}; border-color: {border}; color: {muted}; }}
QPushButton#danger {{
    background: {danger}; color: {danger_text}; border: 1px solid {danger}; font-weight: 600;
}}
QPushButton#danger:hover {{ background: {danger_hover}; border-color: {danger_hover}; }}
QPushButton#danger:focus {{ border: 2px solid {text}; padding: 6px 13px; }}
QPushButton#danger:disabled {{ background: {border}; border-color: {border}; color: {muted}; }}
QPushButton#ghost, QToolButton#ghost {{
    background: transparent; border: 1px solid transparent; color: {text};
}}
QPushButton#ghost:hover, QToolButton#ghost:hover {{ background: {surface_hover}; }}
QPushButton#ghost:focus, QToolButton#ghost:focus {{ border: 2px solid {focus}; padding: 6px 13px; }}
QPushButton#ghost[arrow="true"] {{ font-size: 20px; padding: 3px 0 5px 0; }}
QPushButton#link {{ background: transparent; border: 1px solid transparent; color: {accent}; }}
QPushButton#link:hover {{ background: {accent_soft}; }}
QPushButton#link:focus {{ border: 2px solid {focus}; padding: 6px 13px; }}
QPushButton#small {{ padding: 3px 10px; min-height: 16px; font-size: 12px; }}
QPushButton#small:focus {{ padding: 2px 9px; }}
QToolButton::menu-indicator, QPushButton::menu-indicator {{ image: none; width: 0; }}
QPushButton#chip {{
    background: {accent_soft}; color: {accent_soft_text}; border: 1px solid transparent;
    border-radius: 12px; padding: 2px 10px; min-height: 18px; font-size: 12px; font-weight: 600;
}}
QPushButton#chip:hover {{ border: 1px solid {accent}; }}
QPushButton#chip:focus {{ border: 2px solid {focus}; padding: 1px 9px; }}

/* ---- Menus and tooltips ---- */
QPushButton#menuDanger {{
    background: transparent; color: {danger}; border: 1px solid transparent; border-radius: 6px;
    text-align: left; padding: 7px 15px; min-height: 18px; font-weight: 500;
}}
QPushButton#menuDanger:hover {{ background: {danger_soft}; color: {danger_soft_text}; }}
QPushButton#menuDanger:focus {{ border: 1px solid {focus}; padding: 7px 15px; }}
QPushButton#menuDanger:disabled {{ color: {muted}; background: transparent; }}
QFrame#popover {{ background: {surface_raised}; border: 1px solid {border_strong}; }}
QMenu {{
    background: {surface_raised}; color: {text}; border: 1px solid {border};
    border-radius: 8px; padding: 4px;
}}
QMenu::item {{ padding: 8px 32px 8px 16px; border-radius: 6px; }}
QMenu::right-arrow {{ width: 8px; height: 8px; right: 8px; }}
QMenu::item:selected {{ background: {surface_hover}; }}
QMenu::item:disabled {{ color: {muted}; }}
QMenu::separator {{ height: 1px; background: {border}; margin: 4px 8px; }}
QToolTip {{
    background: {surface_raised}; color: {text}; border: 1px solid {border};
    padding: 6px 8px; border-radius: 6px;
}}

/* ---- Account button ---- */
QToolButton#avatar {{
    background: {accent_soft}; color: {accent_soft_text}; border: 2px solid transparent;
    border-radius: 18px; min-width: 36px; max-width: 36px; min-height: 36px; max-height: 36px;
    padding: 0; font-weight: 600; font-size: 13px;
}}
QToolButton#avatar:hover {{ border: 2px solid {accent}; background: {accent_soft}; }}
QToolButton#avatar:focus {{ border: 2px solid {focus}; padding: 0; }}
QToolButton#avatar::menu-indicator {{ image: none; width: 0; }}

/* ---- Navigation ---- */
QFrame#sidebar {{ background: {sidebar}; border: none; border-right: 1px solid {sidebar_border}; }}
QLabel#brand {{ color: {text}; font-size: 18px; font-weight: 700; }}
QLabel#brandDetail {{ color: {muted}; font-size: 12px; }}
QLabel#navHeading {{ color: {sidebar_heading}; font-size: 12px; font-weight: 600; padding: 12px 12px 4px 12px; }}
QPushButton#navButton {{
    background: transparent; color: {sidebar_text}; border: 1px solid transparent;
    border-radius: 8px; text-align: left; padding: 8px 12px; font-weight: 500;
}}
QPushButton#navButton[rail="true"] {{ padding: 8px 0; text-align: center; }}
QPushButton#navButton[rail="true"]:checked {{ font-weight: 500; }}
QPushButton#navButton:hover {{ background: {sidebar_hover}; }}
QPushButton#navButton:focus {{ border: 1px solid {focus}; }}
QPushButton#navButton:checked {{
    background: {sidebar_active}; color: {sidebar_active_text}; font-weight: 600;
}}

/* ---- Lists and tables ---- */
QListWidget {{
    background: {surface}; border: 1px solid {border}; border-radius: 12px; padding: 4px;
    outline: none;
}}
QListWidget::item {{ padding: 10px 12px; border-radius: 8px; }}
QListWidget::item:hover {{ background: {surface_hover}; }}
QListWidget::item:selected {{ background: {accent_soft}; color: {accent_soft_text}; }}
QTableView, QTableWidget, QTreeWidget {{
    background: {surface}; alternate-background-color: {surface}; border: 1px solid {border};
    border-radius: 12px; gridline-color: {border}; outline: none;
    selection-background-color: {accent_soft}; selection-color: {accent_soft_text};
}}
QTableView::item {{ padding: 0 8px; border-bottom: 1px solid {border}; }}
QTreeWidget::item {{ padding: 3px 0; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{
    background: {table_header}; color: {muted}; border: none; border-bottom: 1px solid {border};
    padding: 9px 8px; font-size: 13px; font-weight: 600;
}}
QTableView::indicator {{ width: 18px; height: 18px; }}
QTableView::indicator:unchecked {{ image: url("{check_off_image}"); }}
QTableView::indicator:checked {{ image: url("{check_on_image}"); }}
QTableView::indicator:checked:disabled {{ image: url("{check_disabled_image}"); }}

/* ---- Calendar of the date field ---- */
QCalendarWidget QTableView {{ border: none; border-radius: 0; }}
QCalendarWidget QTableView::item {{ padding: 0; border: none; }}
QCalendarWidget QAbstractItemView:disabled {{ color: {border_strong}; }}

/* ---- Progress, scroll bars, tabs, status bar ---- */
QProgressBar {{ background: {border}; border: none; border-radius: 3px; }}
QProgressBar::chunk {{ border-radius: 3px; background: {danger}; }}
QProgressBar[level="2"]::chunk {{ background: {warning}; }}
QProgressBar[level="3"]::chunk, QProgressBar[level="4"]::chunk {{ background: {success}; }}
QProgressBar[role="progress"]::chunk {{ background: {accent}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle {{ background: {border}; border-radius: 4px; min-height: 28px; min-width: 28px; }}
QScrollBar::handle:hover {{ background: {border_strong}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{
    background: transparent; color: {muted}; padding: 10px 16px; border: none;
    border-bottom: 2px solid transparent; font-weight: 500;
}}
QTabBar::tab:hover {{ color: {text}; }}
QTabBar::tab:selected {{ color: {text}; border-bottom: 2px solid {accent}; font-weight: 600; }}

/* ---- Segmented controls (switches and tab bars drawn as one strip) ---- */
QPushButton#segment, QTabWidget#segmented QTabBar::tab {{
    background: {surface}; color: {muted}; border: 1px solid {border_strong};
    border-right-width: 0; border-radius: 0; padding: 6px 14px; min-height: 20px;
    font-weight: 600; font-size: 13px;
}}
QPushButton#segment[position="first"], QTabWidget#segmented QTabBar::tab:first {{
    border-top-left-radius: 8px; border-bottom-left-radius: 8px;
}}
QPushButton#segment[position="last"], QTabWidget#segmented QTabBar::tab:last {{
    border-right-width: 1px; border-top-right-radius: 8px; border-bottom-right-radius: 8px;
}}
QPushButton#segment:hover, QTabWidget#segmented QTabBar::tab:hover {{ color: {text}; background: {surface_hover}; }}
QPushButton#segment:checked, QTabWidget#segmented QTabBar::tab:selected {{
    background: {accent_soft}; color: {accent_soft_text}; border-bottom: 1px solid {border_strong};
}}
QPushButton#segment:focus {{ border: 2px solid {focus}; padding: 5px 13px; }}
QTabWidget#segmented QTabBar::tab:selected:focus {{ border: 2px solid {focus}; padding: 5px 13px; }}
QStatusBar {{ background: {surface}; color: {muted}; border-top: 1px solid {border}; font-size: 12px; }}
"""


_active_theme = "light"


def current_palette() -> Palette:
    """Summary: The colours now in use, for the few things a widget paints itself."""
    return PALETTES[_active_theme]


def font_family() -> str:
    """Summary: The family the stylesheet asks for: Inter when it is loaded, else Segoe UI."""
    families = set(QFontDatabase.families())
    for family in (FONT_FAMILY, *FALLBACK_FAMILIES):
        if family in families:
            return family
    return FALLBACK_FAMILIES[-1]


def load_fonts() -> list[str]:
    """Summary: Register the bundled Inter files with Qt (safe to call more than once).

    Returns:
        The files that could not be loaded (empty when all are fine).
    """
    missing = []
    for name in FONT_FILES:
        if QFontDatabase.addApplicationFont(str(FONTS / name)) < 0:
            missing.append(name)
    return missing


def build_stylesheet(theme: str) -> str:
    """Summary: The Qt stylesheet of a theme.

    Args:
        theme: "light" or "dark".
    """
    return _STYLESHEET.format(
        **asdict(PALETTES[theme]),
        font_family=font_family(),
        arrow_image=arrow_image(theme).as_posix(),
        check_off_image=asset_image("check_off", theme).as_posix(),
        check_on_image=asset_image("check_on", theme).as_posix(),
        check_disabled_image=asset_image("check_disabled", theme).as_posix(),
    )


def icon_names() -> list[str]:
    """Summary: The line icons that are bundled (the sidebar and the date field)."""
    return sorted(path.stem for path in ICONS.glob("*.svg"))


def icon(name: str, color: str, size: int = 20) -> QIcon:
    """Summary: A bundled line icon drawn in one colour, sharp on high-DPI screens.

    Args:
        name: File name without .svg in app/views/assets/icons.
        color: #rrggbb; replaces the icon's currentColor.
        size: Size in logical pixels.
    """
    svg = (ICONS / f"{name}.svg").read_text(encoding="utf-8").replace("currentColor", color)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    screen = QGuiApplication.primaryScreen() if QGuiApplication.instance() else None
    ratio = screen.devicePixelRatio() if screen is not None else 1.0
    pixmap = QPixmap(int(size * ratio), int(size * ratio))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return QIcon(pixmap)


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
        QPalette.ColorRole.ToolTipBase: colors.surface_raised,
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
    """Applies a theme and the bundled font to the whole application."""

    theme_changed = Signal(str)

    def __init__(self, application: QApplication, theme: str = "light") -> None:
        super().__init__()
        self._application = application
        self._theme = theme if theme in PALETTES else "light"
        application.setStyle("Fusion")  # draws the same on every Windows version
        load_fonts()
        font = QFont(font_family())
        font.setPixelSize(BODY_SIZE_PX)
        application.setFont(font)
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
        global _active_theme
        _active_theme = self._theme
        self._application.setPalette(_qt_palette(PALETTES[self._theme]))
        self._application.setStyleSheet(build_stylesheet(self._theme))


def theme_button_text(theme: str) -> str:
    """Summary: Label of the button that switches away from the given theme."""
    return "Dark mode" if theme == "light" else "Light mode"
