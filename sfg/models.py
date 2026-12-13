from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Page:
    """One gallery page; PDF page numbers are zero-based, local numbers one-based."""

    path: Path
    group: int
    local: int
    total: int
    pdf_page: int | None
