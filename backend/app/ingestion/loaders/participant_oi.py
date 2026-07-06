from collections.abc import Sequence
from typing import ClassVar

from app.core.enums import FileKey
from app.ingestion.loaders.base import BaseLoader


class ParticipantOiLoader(BaseLoader):
    table_name: ClassVar[str] = "fo_participant_oi"
    conflict_columns: ClassVar[Sequence[str] | None] = ["trade_date", "participant"]
    file_key: ClassVar[FileKey] = FileKey.FO_PARTICIPANT_OI
