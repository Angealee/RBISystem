"""Every text colour is readable on its background (WCAG 2.2 AA) in both themes."""

import pytest

from app.views.theme import PALETTES

TEXT = 4.5        # normal text
NON_TEXT = 3.0    # control outlines and the focus ring

TEXT_PAIRS = (
    ("text", "background"), ("text", "surface"), ("text", "surface_raised"),
    ("text", "surface_hover"), ("text", "input_background"),
    ("muted", "background"), ("muted", "surface"), ("muted", "table_header"),
    ("accent_text", "accent"), ("accent_text", "accent_hover"),
    ("accent", "surface"),                        # link buttons and the selected tab
    ("accent_soft_text", "accent_soft"),
    ("danger_text", "danger"), ("danger", "surface"), ("danger", "background"),
    ("danger_soft_text", "danger_soft"),
    ("warning_soft_text", "warning_soft"),
    ("success", "background"), ("success", "surface"), ("success_soft_text", "success_soft"),
    ("info_soft_text", "info_soft"),
    ("sidebar_text", "sidebar"), ("sidebar_heading", "sidebar"),
    ("sidebar_text", "sidebar_hover"), ("sidebar_active_text", "sidebar_active"),
    ("panel_text", "panel"),
)
NON_TEXT_PAIRS = (
    ("border_strong", "surface"), ("border_strong", "input_background"),
    ("focus", "surface"), ("focus", "background"), ("danger", "input_background"),
)


def luminance(colour: str) -> float:
    """Relative luminance of a #rrggbb colour."""
    channels = [int(colour.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def ratio(first: str, second: str) -> float:
    lighter, darker = sorted((luminance(first), luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def test_the_formula_matches_known_values():
    assert ratio("#000000", "#ffffff") == pytest.approx(21.0)
    assert ratio("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


@pytest.mark.parametrize("theme", sorted(PALETTES))
def test_text_is_readable(theme):
    palette = PALETTES[theme]
    failing = [
        f"{fg} on {bg}: {ratio(getattr(palette, fg), getattr(palette, bg)):.2f}"
        for fg, bg in TEXT_PAIRS if ratio(getattr(palette, fg), getattr(palette, bg)) < TEXT]
    assert failing == []


@pytest.mark.parametrize("theme", sorted(PALETTES))
def test_controls_and_focus_are_visible(theme):
    palette = PALETTES[theme]
    failing = [
        f"{fg} on {bg}: {ratio(getattr(palette, fg), getattr(palette, bg)):.2f}"
        for fg, bg in NON_TEXT_PAIRS if ratio(getattr(palette, fg), getattr(palette, bg)) < NON_TEXT]
    assert failing == []


def test_both_themes_define_the_same_tokens():
    assert set(vars(PALETTES["light"])) == set(vars(PALETTES["dark"]))
