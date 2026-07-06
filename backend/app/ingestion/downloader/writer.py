import contextlib
import logging
from pathlib import Path
from typing import Self

import aiofiles
import aiofiles.os

logger = logging.getLogger(__name__)


class FileWriter:
    """
    Writes raw bytes to disk asynchronously using ``aiofiles``.

    Writes atomically — bytes land in a ``.tmp`` sibling file first,
    then the file is renamed to ``dest`` only on a complete write.
    A crash or cancellation mid-write leaves a ``.tmp`` orphan that
    is cleaned up on the next run, never a silently corrupt target file.

    Usage::

        writer = FileWriter()
        path = await writer.write(
            dest=Path("/data/raw/20260306/bulk_06032026.csv"), data=b"..."
        )
    """

    async def write(self: Self, *, dest: Path, data: bytes) -> Path:
        """
        Writes ``data`` to ``dest`` atomically.

        Creates parent directories if they do not exist.
        If ``dest`` already exists it is overwritten — the service is
        responsible for skipping already-downloaded files before calling here.

        Parameters
        ----------
        dest:
            Absolute path to the target file.
        data:
            Raw bytes to write.

        Returns
        -------
        Path
            The finalised ``dest`` path, for chaining into the extractor.
        """
        await aiofiles.os.makedirs(dest.parent, exist_ok=True)

        tmp = dest.with_suffix(dest.suffix + ".tmp")

        try:
            async with aiofiles.open(tmp, mode="wb") as fh:
                await fh.write(data)

            await aiofiles.os.rename(tmp, dest)
        except BaseException:
            # Clean up the orphaned .tmp file on any failure including
            # asyncio.CancelledError so partial files never accumulate.
            with contextlib.suppress(FileNotFoundError):
                await aiofiles.os.remove(tmp)
            raise

        logger.debug("File written", extra={"dest": str(dest), "bytes": len(data)})
        return dest
