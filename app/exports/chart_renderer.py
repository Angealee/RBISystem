"""Draws the dashboard and report charts as PNG pictures.

Detailed:
    matplotlib is used without pyplot (no global state), with the Agg backend,
    so charts can be drawn at any time and in any thread. Each chart is drawn for
    a theme: the on-screen charts follow the application's light or dark theme,
    and the PDF reports always use the light one.

    Colour follows the data-visualisation rules: one hue for one measure, blue
    and orange (validated for colour-blind readers) when two groups are compared,
    quiet grid lines, labels in text colour (never the series colour), values
    written on the bars so nothing depends on colour alone.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from io import BytesIO

import matplotlib
from matplotlib import font_manager
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, MaxNLocator

from app.core.paths import bundle_directory
from app.models.reports import CivilCount, MonthCount, PyramidRow, ZoneCount

FIGURE_WIDTH_INCHES = 6.4
FIGURE_HEIGHT_INCHES = 3.6
DPI = 170
CHART_FONTS = bundle_directory() / "app" / "views" / "assets" / "fonts"


def _use_app_font() -> None:
    """Draw chart text in Inter, like the screens; DejaVu Sans when Inter is missing."""
    found = False
    for path in sorted(CHART_FONTS.glob("Inter-*.ttf")):
        font_manager.fontManager.addfont(str(path))
        found = True
    matplotlib.rcParams["font.family"] = ["Inter", "DejaVu Sans"] if found else ["DejaVu Sans"]


_use_app_font()
MAXIMUM_ZONES_SHOWN = 12
BANDS = tuple(f"{start}-{start + 4}" for start in range(0, 80, 5)) + ("80+",)


@dataclass(frozen=True)
class ChartTheme:
    """Colours of one theme."""

    surface: str
    text: str
    muted: str
    grid: str
    first: str    # series slot 1 (blue)
    second: str   # series slot 2 (orange)


THEMES = {
    "light": ChartTheme("#ffffff", "#0f1a1f", "#56656c", "#e2e8eb", "#2a78d6", "#eb6834"),
    "dark": ChartTheme("#121c20", "#e6eef0", "#97a8ae", "#25343a", "#3987e5", "#d95926"),
}


def _theme(name: str) -> ChartTheme:
    return THEMES.get(name, THEMES["light"])


def _figure(theme: ChartTheme):
    figure = Figure(figsize=(FIGURE_WIDTH_INCHES, FIGURE_HEIGHT_INCHES), dpi=DPI,
                    facecolor=theme.surface)
    axes = figure.add_subplot(111, facecolor=theme.surface)
    for side in ("top", "right"):
        axes.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        axes.spines[side].set_color(theme.grid)
    axes.tick_params(colors=theme.muted, labelsize=9, length=0)
    return figure, axes


def _png(figure: Figure, theme: ChartTheme) -> bytes:
    buffer = BytesIO()
    figure.savefig(buffer, format="png", facecolor=theme.surface)
    return buffer.getvalue()


def _empty(theme: ChartTheme, message: str = "No data yet") -> bytes:
    figure, axes = _figure(theme)
    axes.set_axis_off()
    axes.text(0.5, 0.5, message, ha="center", va="center", color=theme.muted, fontsize=11,
              transform=axes.transAxes)
    return _png(figure, theme)


def _thousands(value: float, _position=None) -> str:
    return f"{abs(value):,.0f}"


def pyramid_chart(rows: Sequence[PyramidRow], theme_name: str = "light") -> bytes:
    """Summary: Population pyramid, males to the left and females to the right."""
    theme = _theme(theme_name)
    if not rows:
        return _empty(theme)
    counts = {(row.age_band, row.sex): row.inhabitant_count for row in rows}
    males = [counts.get((band, "Male"), 0) for band in BANDS]
    females = [counts.get((band, "Female"), 0) for band in BANDS]
    figure, axes = _figure(theme)
    positions = range(len(BANDS))
    axes.barh(positions, [-value for value in males], height=0.72, color=theme.first,
              edgecolor=theme.surface, linewidth=1.2, label="Male")
    axes.barh(positions, females, height=0.72, color=theme.second,
              edgecolor=theme.surface, linewidth=1.2, label="Female")
    axes.set_yticks(list(positions), BANDS)
    axes.xaxis.set_major_formatter(FuncFormatter(_thousands))
    axes.xaxis.set_major_locator(MaxNLocator(nbins=7, integer=True))
    axes.axvline(0, color=theme.grid, linewidth=1)
    axes.grid(axis="x", color=theme.grid, linewidth=0.7)
    axes.set_axisbelow(True)
    peak = max(max(males), max(females), 1)
    axes.set_xlim(-peak * 1.18, peak * 1.18)
    for position, (male, female) in enumerate(zip(males, females)):
        if male:
            axes.text(-male - peak * 0.02, position, f"{male:,}", ha="right", va="center",
                      fontsize=8, color=theme.text)
        if female:
            axes.text(female + peak * 0.02, position, f"{female:,}", ha="left", va="center",
                      fontsize=8, color=theme.text)
    legend = axes.legend(loc="lower right", frameon=False, fontsize=9, ncols=2,
                         bbox_to_anchor=(1.0, 1.0))
    for text in legend.get_texts():
        text.set_color(theme.text)
    figure.subplots_adjust(left=0.09, right=0.98, top=0.9, bottom=0.08)
    return _png(figure, theme)


def _horizontal_bars(labels: list[str], values: list[int], theme: ChartTheme,
                     show_share: bool) -> bytes:
    figure, axes = _figure(theme)
    positions = list(range(len(labels)))
    axes.barh(positions, values, height=0.62, color=theme.first, edgecolor=theme.surface,
              linewidth=1.2)
    axes.set_yticks(positions, labels)
    axes.invert_yaxis()
    axes.xaxis.set_major_formatter(FuncFormatter(_thousands))
    axes.xaxis.set_major_locator(MaxNLocator(nbins=6, integer=True))
    axes.grid(axis="x", color=theme.grid, linewidth=0.7)
    axes.set_axisbelow(True)
    peak = max(values + [1])
    total = sum(values) or 1
    axes.set_xlim(0, peak * 1.22)
    for position, value in enumerate(values):
        text = f"{value:,}" + (f"  ({value / total:.0%})" if show_share else "")
        axes.text(value + peak * 0.015, position, text, ha="left", va="center", fontsize=9,
                  color=theme.text)
    figure.subplots_adjust(left=0.22, right=0.97, top=0.96, bottom=0.1)
    return _png(figure, theme)


def zone_chart(rows: Sequence[ZoneCount], theme_name: str = "light") -> bytes:
    """Summary: Residents per zone, largest first (the smallest are folded into "Other")."""
    theme = _theme(theme_name)
    ranked = sorted(rows, key=lambda row: (-row.inhabitant_count, row.zone_name))
    if not ranked or not sum(row.inhabitant_count for row in ranked):
        return _empty(theme)
    labels = [row.zone_name for row in ranked[:MAXIMUM_ZONES_SHOWN]]
    values = [row.inhabitant_count for row in ranked[:MAXIMUM_ZONES_SHOWN]]
    rest = ranked[MAXIMUM_ZONES_SHOWN:]
    if rest:
        labels.append(f"Other ({len(rest)} zones)")
        values.append(sum(row.inhabitant_count for row in rest))
    return _horizontal_bars(labels, values, theme, show_share=False)


def civil_status_chart(rows: Sequence[CivilCount], theme_name: str = "light") -> bytes:
    """Summary: Residents by civil status, with each group's share."""
    theme = _theme(theme_name)
    if not rows or not sum(row.inhabitant_count for row in rows):
        return _empty(theme)
    return _horizontal_bars(
        [row.marital_status for row in rows], [row.inhabitant_count for row in rows], theme,
        show_share=True)


def month_label(label: str) -> str:
    """Summary: "2026-12" as "Dec 2026"."""
    year, month = (int(part) for part in label.split("-"))
    return f"{date(year, month, 1):%b %Y}"


def monthly_chart(rows: Sequence[MonthCount], theme_name: str = "light") -> bytes:
    """Summary: Residents registered per month, oldest on the left."""
    theme = _theme(theme_name)
    if not rows or not sum(row.registered_count for row in rows):
        return _empty(theme)
    figure, axes = _figure(theme)
    positions = list(range(len(rows)))
    values = [row.registered_count for row in rows]
    axes.bar(positions, values, width=0.62, color=theme.first, edgecolor=theme.surface,
             linewidth=1.2)
    axes.set_xticks(positions, [month_label(row.month_label) for row in rows], rotation=35,
                    ha="right")
    axes.yaxis.set_major_formatter(FuncFormatter(_thousands))
    axes.yaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
    axes.grid(axis="y", color=theme.grid, linewidth=0.7)
    axes.set_axisbelow(True)
    peak = max(values + [1])
    axes.set_ylim(0, peak * 1.15)
    for position, value in enumerate(values):
        if value:
            axes.text(position, value + peak * 0.015, f"{value:,}", ha="center", va="bottom",
                      fontsize=9, color=theme.text)
    figure.subplots_adjust(left=0.09, right=0.98, top=0.96, bottom=0.22)
    return _png(figure, theme)
