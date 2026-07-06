import asyncio
import logging
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import ClassVar, Final, override

import pandas as pd

from app.core.enums import FileKey
from app.ingestion.parsers.base import BaseParser
from app.ingestion.parsers.models import ParseResult

logger = logging.getLogger(__name__)

PARTICIPANT_OI_EXPECTED: Final[frozenset[str]] = frozenset(
    {
        "Client Type",
        "Future Index Long",
        "Future Index Short",
        "Future Stock Long",
        "Future Stock Short",
        "Option Index Call Long",
        "Option Index Put Long",
        "Option Index Call Short",
        "Option Index Put Short",
        "Option Stock Call Long",
        "Option Stock Put Long",
        "Option Stock Call Short",
        "Option Stock Put Short",
        "Total Long Contracts",
        "Total Short Contracts",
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

# Aggregation: new NSE format splits Index/Stock, we sum them to match DB
_FUTURE_LONG_COLS: Final[list[str]] = ["Future Index Long", "Future Stock Long"]
_FUTURE_SHORT_COLS: Final[list[str]] = ["Future Index Short", "Future Stock Short"]
_CALL_LONG_COLS: Final[list[str]] = ["Option Index Call Long", "Option Stock Call Long"]
_CALL_SHORT_COLS: Final[list[str]] = ["Option Index Call Short", "Option Stock Call Short"]
_PUT_LONG_COLS: Final[list[str]] = ["Option Index Put Long", "Option Stock Put Long"]
_PUT_SHORT_COLS: Final[list[str]] = ["Option Index Put Short", "Option Stock Put Short"]

PARTICIPANT_MAP: Final[dict[str, str]] = {
    "Client": "CLIENT",
    "DII": "DII",
    "FII": "FII",
    "Pro": "PRO",
}

SKIP_CLIENT_TYPES: Final[frozenset[str]] = frozenset({"TOTAL"})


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

        # New NSE format: line 1 is a title, line 2 is the header, data follows
        raw = await asyncio.to_thread(
            pd.read_csv, path, dtype=str, na_filter=False, skiprows=1
        )
        assert isinstance(raw, pd.DataFrame)
        total_rows = len(raw)

        # Strip whitespace from column names (NSE pads them with spaces)
        raw.columns = raw.columns.str.strip()

        missing = self.expected_columns - set(raw.columns)
        if missing:
            msg = f"Participant OI {path.name!r} missing columns: {missing}"
            raise ValueError(msg)

        if trade_date is None:
            raise ValueError("trade_date is required for ParticipantOiParser")
        trade_date_val = trade_date

        result = pd.DataFrame()
        result["participant"] = (
            raw["Client Type"]
            .str.strip()
            .map(lambda x: PARTICIPANT_MAP.get(x))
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
            except (ValueError, OverflowError):
                return 0

        for src_cols, tgt_col in [
            (_FUTURE_LONG_COLS, "future_long"),
            (_FUTURE_SHORT_COLS, "future_short"),
            (_CALL_LONG_COLS, "option_call_long"),
            (_CALL_SHORT_COLS, "option_call_short"),
            (_PUT_LONG_COLS, "option_put_long"),
            (_PUT_SHORT_COLS, "option_put_short"),
        ]:
            result[tgt_col] = sum(raw[c].map(_parse_oi) for c in src_cols)

        result["total_long"] = raw["Total Long Contracts"].map(_parse_oi)
        result["total_short"] = raw["Total Short Contracts"].map(_parse_oi)

        # Filter out skipped client types (TOTAL row) and invalid participants
        skip_mask = raw["Client Type"].str.strip().isin(SKIP_CLIENT_TYPES)
        invalid_mask = result["participant"].isna()
        reject_mask = skip_mask | invalid_mask
        rejected_rows = int(reject_mask.sum())
        skipped_rows = int(skip_mask.sum())

        clean = result[~reject_mask].copy()
        clean = clean[self.output_columns]
        inserted_rows = len(clean)

        logger.info(
            "Participant OI %s — %d raw rows, %d inserted, %d skipped, %d rejected",
            path.name,
            total_rows,
            inserted_rows,
            skipped_rows,
            rejected_rows,
        )

        return ParseResult(
            trade_date=trade_date_val,
            df=clean,
            total_rows=total_rows,
            inserted_rows=inserted_rows,
            skipped_rows=skipped_rows,
            rejected_rows=rejected_rows,
        )
