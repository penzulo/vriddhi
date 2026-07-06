import asyncio
import logging
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import ClassVar, Final, override

import pandas as pd

from app.core.enums import FileKey
from app.ingestion.parsers.base import BaseParser, to_decimal, to_int
from app.ingestion.parsers.models import ParseResult

logger = logging.getLogger(__name__)

INDEX_SNAPSHOT_EXPECTED: Final[frozenset[str]] = frozenset(
    {
        "Index Name",
        "Open Index Value",
        "High Index Value",
        "Low Index Value",
        "Closing Index Value",
        "Points Change",
        "Change(%)",
        "Volume",
        "Turnover (Rs. Cr.)",
        "P/E",
        "P/B",
        "Div Yield",
    }
)

INDEX_SNAPSHOT_OUTPUT: Final[Sequence[str]] = [
    "trade_date",
    "index_name",
    "open",
    "high",
    "low",
    "close",
    "prev_close",
    "change_pts",
    "change_pct",
    "volume",
    "turnover",
    "pe_ratio",
    "pb_ratio",
    "div_yield",
]


class IndexSnapshotParser(BaseParser):
    file_key: ClassVar[FileKey] = FileKey.INDEX_SNAPSHOT
    expected_columns: ClassVar[frozenset[str]] = INDEX_SNAPSHOT_EXPECTED
    output_columns: ClassVar[Sequence[str]] = INDEX_SNAPSHOT_OUTPUT

    @override
    async def parse(
        self,
        path: Path,
        *,
        trade_date: date | None = None,
    ) -> ParseResult:
        logger.info("Parsing index snapshot: %s", path.name)

        raw = await asyncio.to_thread(pd.read_csv, path, dtype=str, na_filter=False)
        assert isinstance(raw, pd.DataFrame)
        total_rows = len(raw)

        missing = self.expected_columns - set(raw.columns)
        if missing:
            msg = f"Index snapshot {path.name!r} missing columns: {missing}"
            raise ValueError(msg)

        if trade_date is None:
            raise ValueError(
                "trade_date is required for IndexSnapshotParser "
                "(the CSV has no date column)"
            )
        trade_date_val = trade_date

        result = pd.DataFrame()
        result["index_name"] = raw["Index Name"].str.strip()
        result["trade_date"] = trade_date_val

        col_map = [
            ("Open Index Value", "open"),
            ("High Index Value", "high"),
            ("Low Index Value", "low"),
            ("Closing Index Value", "close"),
        ]
        for src_col, tgt_col in col_map:
            result[tgt_col] = to_decimal(raw[src_col])

        result["prev_close"] = Decimal("0")
        result["change_pts"] = to_decimal(raw["Points Change"])
        result["change_pct"] = to_decimal(raw["Change(%)"])
        result["volume"] = to_int(raw["Volume"])
        result["turnover"] = to_decimal(raw["Turnover (Rs. Cr.)"])

        _PE_COL = "P/E"
        _PB_COL = "P/B"
        _DY_COL = "Div Yield"

        result["pe_ratio"] = (
            to_decimal(raw[_PE_COL]) if _PE_COL in raw.columns else None
        )
        result["pb_ratio"] = (
            to_decimal(raw[_PB_COL]) if _PB_COL in raw.columns else None
        )
        result["div_yield"] = (
            to_decimal(raw[_DY_COL]) if _DY_COL in raw.columns else None
        )

        empty_name = result["index_name"] == ""
        null_close = result["close"].isna()
        reject_mask = empty_name | null_close
        rejected_rows = int(reject_mask.sum())

        clean = result[~reject_mask].copy()
        clean = clean[self.output_columns]
        inserted_rows = len(clean)

        logger.info(
            "Index snapshot %s — %d raw rows, %d inserted, %d rejected",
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
