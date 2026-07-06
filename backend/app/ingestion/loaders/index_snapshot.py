from collections.abc import Sequence
from typing import ClassVar

from app.core.enums import FileKey
from app.ingestion.loaders.base import BaseLoader


class IndexSnapshotLoader(BaseLoader):
    table_name: ClassVar[str] = "index_snapshot"
    conflict_columns: ClassVar[Sequence[str] | None] = ["trade_date", "index_name"]
    file_key: ClassVar[FileKey] = FileKey.INDEX_SNAPSHOT
