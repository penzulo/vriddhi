from pathlib import Path
from typing import Self


class BadZipError(Exception):
    """
    Raised when a downloaded file is not a valid ZIP archive.
    """

    def __init__(self, *, path: Path, reason: str) -> None:
        self.path = path
        self.reason = reason
        super().__init__(f"Bad ZIP at {path!r}: {reason}")


class FetchError(Exception):
    """
    Raised when a URL cannot be fetched after all retries are exhausted.
    """

    def __init__(
        self: Self, *, url: str, reason: str, status_code: int | None = None
    ) -> None:
        self.url = url
        self.reason = reason
        self.status_code = status_code
        super().__init__(f"Failed to fetch {url!r}: {reason}")
