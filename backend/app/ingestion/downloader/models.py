from dataclasses import dataclass, field
from datetime import date
from pathlib import Path


@dataclass
class DownloadResult:
    file_ky: str
    date: date
    url: str
    local_path: Path | None = None
    success: bool = False
    error: str | None = None
    extracted_files: list = field(default_factory=list)
