import asyncio
import logging
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import ClassVar, Final, override

import pandas as pd

from app.core.enums import FileKey
from app.ingestion.parsers.base import BaseParser
from app.ingestion.parsers.models import ParseResult

logger = logging.getLogger(__name__)


def _to_decimal(col: pd.Series) -> pd.Series:
    """Parse a string Series into ``Decimal`` objects (``object`` dtype)."""
    numeric = pd.to_numeric(col.str.strip(), errors="coerce")
    return numeric.map(
        lambda x: Decimal(str(x)) if pd.notna(x) else None
    )


def _to_int(col: pd.Series) -> pd.Series:
    """Parse a string Series into ``int``, filling unparseable values with 0."""
    numeric = pd.to_numeric(col.str.strip(), errors="coerce")
    return numeric.fillna(0).astype(int)

# UDiFF column names as published by NSE (ISO 20022 market practice)
UDIFF_COLUMNS: Final[frozenset[str]] = frozenset(
    {
        "TckrSymb",
        "FinInstrmNm",
        "FinInstrmTp",
        "SctySrs",
        "ISIN",
        "TradDt",
        "OpnPric",
        "HghPric",
        "LwPric",
        "ClsPric",
        "LastPric",
        "PrvsClsgPric",
        "TtlNbOfTxsExctd",
        "TtlTradgVol",
        "TtlTrfVal",
        "SttlmPric",
    }
)

OUTPUT_COLUMNS: Final[Sequence[str]] = [
    "symbol",
    "trade_date",
    "open",
    "high",
    "low",
    "close",
    "prev_close",
    "last_price",
    "vwap",
    "volume",
    "turnover",
    "trades",
]


class CmBhavcopyParser(BaseParser):
    """Parse NSE cash-market EoD bhavcopy (UDiFF CSV) into a typed DataFrame.

    Corresponds to ``FileKey.CM_BHAVCOPY_UDIFF`` — the primary CM data
    source that covers every NSE-listed equity for one trading day.

    The parser:

    * reads the full CSV as strings (no early type coercion)
    * validates that all expected UDiFF columns are present
    * filters to ``SctySrs == 'EQ'`` and ``FinInstrmTp == 'STK'``
    * applies type coercion and discards rows with empty symbols or null
      close prices (``rejected_rows``)
    * returns a ``ParseResult`` with the typed DataFrame
    """

    file_key: ClassVar[FileKey] = FileKey.CM_BHAVCOPY_UDIFF
    expected_columns: ClassVar[frozenset[str]] = UDIFF_COLUMNS
    output_columns: ClassVar[Sequence[str]] = OUTPUT_COLUMNS

    @override
    async def parse(
        self,
        path: Path,
        *,
        trade_date: date | None = None,
    ) -> ParseResult:
        logger.info("Parsing CM bhavcopy: %s", path.name)

        raw = await asyncio.to_thread(
            pd.read_csv, path, dtype=str, na_filter=False
        )
        # pyright doesn't narrow the union from read_csv's overloads
        assert isinstance(raw, pd.DataFrame)
        total_rows = len(raw)

        # ── Schema validation ──────────────────────────────────────────
        missing = self.expected_columns - set(raw.columns)
        if missing:
            msg = f"CM bhavcopy {path.name!r} missing columns: {missing}"
            raise ValueError(msg)

        # ── Row filtering (EQ / STK only) ─────────────────────────────
        eq_mask = (raw["SctySrs"].str.strip() == "EQ") & (
            raw["FinInstrmTp"].str.strip() == "STK"
        )
        filtered = raw[eq_mask].copy()
        skipped_rows = total_rows - len(filtered)

        if filtered.empty:
            return ParseResult(
                trade_date=trade_date or date.min,
                df=pd.DataFrame({col: [] for col in self.output_columns}),
                total_rows=total_rows,
                inserted_rows=0,
                skipped_rows=total_rows,
                rejected_rows=0,
            )

        # ── Trade date ─────────────────────────────────────────────────
        trade_date_val: date
        if trade_date is not None:
            trade_date_val = trade_date
        else:
            # UDiFF TradDt is ISO-8601 (e.g. "2026-03-06")
            dt = self._parse_date_iso(filtered["TradDt"].iloc[0])
            assert dt is not None, "Trade date column is empty or invalid"
            trade_date_val = dt

        # ── Build typed DataFrame ──────────────────────────────────────
        result = pd.DataFrame()
        result["symbol"] = filtered["TckrSymb"].str.strip()
        result["trade_date"] = trade_date_val

        # Decimal columns (order must match OUTPUT_COLUMNS)
        for src_col, tgt_col in [
            ("OpnPric", "open"),
            ("HghPric", "high"),
            ("LwPric", "low"),
            ("ClsPric", "close"),
            ("PrvsClsgPric", "prev_close"),
            ("LastPric", "last_price"),
            ("SttlmPric", "vwap"),
        ]:
            result[tgt_col] = _to_decimal(filtered[src_col])

        # Integer columns
        result["volume"] = _to_int(filtered["TtlTradgVol"])
        result["turnover"] = _to_decimal(filtered["TtlTrfVal"])
        result["trades"] = _to_int(filtered["TtlNbOfTxsExctd"])

        # ── Reject invalid rows ────────────────────────────────────────
        empty_symbol = result["symbol"] == ""
        null_close = result["close"].isna()
        reject_mask = empty_symbol | null_close
        rejected_rows = int(reject_mask.sum())

        clean = result[~reject_mask].copy()
        inserted_rows = len(clean)

        logger.info(
            "CM bhavcopy %s — %d raw rows, %d EQ/STK, %d inserted, "
            "%d skipped, %d rejected",
            path.name,
            total_rows,
            inserted_rows,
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
