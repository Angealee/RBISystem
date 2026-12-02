"""Facts shared by the PDF and Excel exporters."""

from dataclasses import dataclass
from datetime import datetime

PRIVACY_LINES = (
    "CONFIDENTIAL. This report contains personal information protected by the Data Privacy "
    "Act of 2012 (RA 10173).",
    "Use it only for official barangay purposes.",
)


@dataclass(frozen=True)
class ReportHeader:
    """Facts printed on every page."""

    title: str
    location: str
    generated_by: str
    generated_at: datetime
