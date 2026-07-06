from collections.abc import Sequence
from typing import ClassVar

from app.core.enums import FileKey
from app.ingestion.loaders.base import BaseLoader


class CmEodLoader(BaseLoader):
    table_name: ClassVar[str] = "cm_eod"
    conflict_columns: ClassVar[Sequence[str] | None] = ["symbol", "trade_date"]
    file_key: ClassVar[FileKey] = FileKey.CM_BHAVCOPY_UDIFF
