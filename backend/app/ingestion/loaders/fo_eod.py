from collections.abc import Sequence
from typing import ClassVar

from app.core.enums import FileKey
from app.ingestion.loaders.base import BaseLoader


class FoEodLoader(BaseLoader):
    table_name: ClassVar[str] = "fo_eod"
    conflict_columns: ClassVar[Sequence[str] | None] = None
    file_key: ClassVar[FileKey] = FileKey.FO_BHAVCOPY_UDIFF
