"""Counting the work an algorithm does."""

from dataclasses import dataclass


@dataclass
class OperationCount:
    """Comparisons and element moves made so far."""

    comparisons: int = 0
    moves: int = 0
