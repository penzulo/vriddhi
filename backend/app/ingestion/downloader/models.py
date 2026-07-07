from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Self

from app.core.enums import DownloadStatus, FileKey


@dataclass(frozen=True)
class DownloadResult:
    """
    Outcome of a single file download attempt.
    """

    key: FileKey
    status: DownloadStatus
    trade_date: date
    path: Path | None = None
    extracted: list[Path] = field(default_factory=list)
    error: str | None = None
    url: str | None = None
    file_name: str | None = None
    file_size_bytes: int = 0
    download_seconds: float | None = None


@dataclass(frozen=True)
class EodDownloadSummary:
    """
    Aggregated results for all files in one trading date.
    """

    trade_date: date
    results: list[DownloadResult]

    @property
    def succeeded(self: Self) -> list[DownloadResult]:
        return [r for r in self.results if r.status == DownloadStatus.SUCCESS]

    @property
    def failed(self: Self) -> list[DownloadResult]:
        return [
            r
            for r in self.results
            if r.status
            not in {
                DownloadStatus.SUCCESS,
                DownloadStatus.SKIPPED,
                DownloadStatus.MANUAL_REQUIRED,
                DownloadStatus.ALREADY_EXISTS,
            }
        ]

    @property
    def all_critical_succeeded(self: Self) -> bool:
        """
        True if all non-manual, non-skip keys downloaded successfully.
        Used by the pipeline to decide whether to proceed to parsing.
        """
        return len(self.failed) == 0
