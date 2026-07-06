import asyncio
import logging
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import ClassVar, Final, override

import pandas as pd

from app.core.enums import FileKey, ParticipantType
from app.ingestion.parsers.base import BaseParser
from app.ingestion.parsers.models import ParseResult

logger = logging.getLogger(__name__)

PARTICIPANT_OI_EXPECTED: Final[frozenset[str]] = frozenset(
    {
        "Date",
        "Participant Type",
        "Future Long",
        "Future Short",
        "Option Call Long",
        "Option Call Short",
        "Option Put Long",
        "Option Put Short",
        "Total Long",
        "Total Short",
    }
)

PARTICIPANT_OI_OUTPUT: Final[Sequence[str]] = [
    "trade_date",
    "participant",
    "future_long",
    "future_short",
    "option_call_long",
    "option_call_short",
    "option_put_long",
    "option_put_short",
    "total_long",
    "total_short",
]

# Source column → target column mapping for OI value columns
_OI_COL_MAP: Final[dict[str, str]] = {
    "Future Long": "future_long",
    "Future Short": "future_short",
    "Option Call Long": "option_call_long",
    "Option Call Short": "option_call_short",
    "Option Put Long": "option_put_long",
    "Option Put Short": "option_put_short",
    "Total Long": "total_long",
    "Total Short": "total_short",
}

VALID_PARTICIPANTS: Final[frozenset[str]] = frozenset({"FII", "DII", "PRO", "CLIENT"})


class ParticipantOiParser(BaseParser):
    file_key: ClassVar[FileKey] = FileKey.FO_PARTICIPANT_OI
    expected_columns: ClassVar[frozenset[str]] = PARTICIPANT_OI_EXPECTED
    output_columns: ClassVar[Sequence[str]] = PARTICIPANT_OI_OUTPUT

    @override
    async def parse(
        self,
        path: Path,
        *,
        trade_date: date | None = None,
    ) -> ParseResult:
        logger.info("Parsing participant OI: %s", path.name)

        raw = await asyncio.to_thread(pd.read_csv, path, dtype=str, na_filter=False)
        assert isinstance(raw, pd.DataFrame)
        total_rows = len(raw)

        missing = self.expected_columns - set(raw.columns)
        if missing:
            msg = f"Participant OI {path.name!r} missing columns: {missing}"
            raise ValueError(msg)

        trade_date_val: date
        if trade_date is not None:
            trade_date_val = trade_date
        else:
            dt = self._parse_date_iso(raw["Date"].iloc[0])
            assert dt is not None, "Date column is empty or invalid"
            trade_date_val = dt

        result = pd.DataFrame()
        result["participant"] = (
            raw["Participant Type"]
            .str.strip()
            .map(lambda x: ParticipantType(x) if x in VALID_PARTICIPANTS else None)
        )
        result["trade_date"] = trade_date_val

        def _parse_oi(val: object) -> int:
            if val is None:
                return 0
            s = str(val).strip().replace(",", "")
            if not s:
                return 0
            try:
                return int(float(s))
            except ValueError, OverflowError:
                return 0

        for src_col, tgt_col in _OI_COL_MAP.items():
            result[tgt_col] = raw[src_col].map(_parse_oi)

        empty_participant = result["participant"].isna()
        rejected_rows = int(empty_participant.sum())

        clean = result[~empty_participant].copy()
        clean = clean[self.output_columns]
        inserted_rows = len(clean)

        logger.info(
            "Participant OI %s — %d raw rows, %d inserted, %d rejected",
            path.name,
            total_rows,
            inserted_rows,
            rejected_rows,
        )

        return ParseResult(
            trade_date=trade_date_val,
            df=clean,
            total_rows=total_rows,
            inserted_rows=inserted_rows,
            skipped_rows=0,
            rejected_rows=rejected_rows,
        )
