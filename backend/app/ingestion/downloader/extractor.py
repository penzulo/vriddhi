import asyncio
import logging
import zipfile
from pathlib import Path
from typing import Self

from app.core.exceptions import BadZipError

logger = logging.getLogger(__name__)

EXTRACTED_SUBDIR = "extracted"


class FileExtractor:
    """
    Extracts a ZIP archive to a sibling ``extracted/`` subdirectory.

    Offloads the blocking decompression work to a thread pool via
    ``asyncio.to_thread()`` so the event loop remains free during
    extraction — critical when multiple downloads are in flight concurrently.

    The source ZIP is never deleted here. Cleanup policy lives in
    ``pipeline.py`` and only runs after a confirmed successful DB load.

    Usage::

        extractor = FileExtractor()
        paths = await extractor.extract(zip_path=Path("/data/raw/20260306/fo_mkt.zip"))
    """

    async def extract(self: Self, *, zip_path: Path) -> list[Path]:
        """
        Extracts ``zip_path`` to ``zip_path.parent / EXTRACTED_SUBDIR /``.

        Parameters
        ----------
        zip_path:
            Path to an existing ZIP file on disk.

        Returns
        -------
        list[Path]
            Absolute paths of every file extracted from the archive,
            sorted for deterministic ordering. Empty list if the ZIP
            contains no files (unusual but not treated as an error here —
            the parser is responsible for detecting empty input).

        Raises
        ------
        BadZipError
            If ``zip_path`` is not a valid ZIP file or is corrupt.
        FileNotFoundError
            If ``zip_path`` does not exist.
        """
        if not zip_path.exists():
            raise FileNotFoundError(f"ZIP not found: {zip_path!r}")

        extract_dir = zip_path.parent / EXTRACTED_SUBDIR

        logger.debug(
            "Extracting ZIP.",
            extra={"zip": str(zip_path), "extract_dir": str(extract_dir)},
        )

        try:
            extracted = await asyncio.to_thread(
                self._sync_extract, zip_path, extract_dir
            )
        except BadZipError:
            raise
        except Exception as exc:
            raise BadZipError(path=zip_path, reason=str(exc)) from exc

        logger.debug(
            "ZIP extracted", extra={"zip": str(zip_path), "file_count": len(extracted)}
        )

        return extracted

    @staticmethod
    def _sync_extract(zip_path: Path, extract_dir: Path) -> list[Path]:
        """
        Synchronous extraction body executed in a thread pool worker.

        Must not call any async primitives — ``asyncio.to_thread`` runs
        this in a regular OS thread, not on the event loop.
        """
        extract_dir.mkdir(parents=True, exist_ok=True)

        try:
            with zipfile.ZipFile(zip_path, mode="r") as zf:
                # Validate the archive before extracting - catches truncated
                # downloads that parsed the HTTP response size check.
                bad = zf.testzip()
                if bad is not None:
                    raise BadZipError(
                        path=zip_path, reason=f"First bad file in archive: {bad:!r}"
                    )
                zf.extractall(extract_dir)
                return sorted(extract_dir / name for name in zf.namelist())
        except zipfile.BadZipFile as exc:
            raise BadZipError(path=zip_path, reason=str(exc)) from exc
