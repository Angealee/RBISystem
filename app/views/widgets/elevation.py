"""Soft shadows for the few raised surfaces.

Detailed:
    Qt style sheets cannot draw a box shadow, so raised surfaces (the sign-in card,
    menus, popovers and toasts) get a QGraphicsDropShadowEffect. Ordinary cards use
    a 1 px border instead: many shadows slow down drawing and add clutter.
"""

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QWidget

# level -> (blur radius, vertical offset, opacity 0-255)
LEVELS = {1: (12, 2, 28), 2: (24, 6, 36), 3: (40, 12, 46)}


def apply_elevation(widget: QWidget, level: int = 2) -> QGraphicsDropShadowEffect:
    """Summary: Give a widget a soft shadow (level 1 = slight, 3 = floating).

    Returns:
        The effect, so a caller can change or remove it.
    """
    blur, offset, alpha = LEVELS.get(level, LEVELS[2])
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, offset)
    effect.setColor(QColor(15, 26, 31, alpha))
    widget.setGraphicsEffect(effect)
    return effect
