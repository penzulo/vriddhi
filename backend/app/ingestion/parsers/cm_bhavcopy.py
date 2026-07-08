import asyncio
import logging
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path
from typing import ClassVar, Final, override

import pandas as pd

from app.core.enums import FileKey
from app.ingestion.parsers.base import BaseParser, to_decimal, to_int
from app.ingestion.parsers.models import ParseResult

logger = logging.getLogger(__name__)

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

# Legacy bhavcopy format (pre-July 2024, used before NSE's UDiFF transition)
LEGACY_CM_COLUMNS: Final[frozenset[str]] = frozenset(
    {
        "SYMBOL",
        "SERIES",
        "OPEN",
        "HIGH",
        "LOW",
        "CLOSE",
        "LAST",
        "PREVCLOSE",
        "TOTTRDQTY",
        "TOTTRDVAL",
        "TIMESTAMP",
    }
)

LEGACY_TO_UDIFF: Final[dict[str, str]] = {
    "SYMBOL": "TckrSymb",
    "SERIES": "SctySrs",
    "OPEN": "OpnPric",
    "HIGH": "HghPric",
    "LOW": "LwPric",
    "CLOSE": "ClsPric",
    "LAST": "LastPric",
    "PREVCLOSE": "PrvsClsgPric",
    "TOTTRDQTY": "TtlTradgVol",
    "TOTTRDVAL": "TtlTrfVal",
    "TIMESTAMP": "TradDt",
}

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
    """Parse NSE cash-market EoD bhavcopy into a typed DataFrame.

    Handles both UDiFF (post-July 2024) and legacy (pre-July 2024) CSV
    formats by detecting the column set at parse time.

    Corresponds to ``FileKey.CM_BHAVCOPY_UDIFF`` — the primary CM data
    source that covers every NSE-listed equity for one trading day.

    * reads the full CSV as strings (no early type coercion)
    * detects format (UDiFF or legacy) from column names
    * normalises legacy columns to UDiFF naming, filling defaults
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

        raw = await asyncio.to_thread(pd.read_csv, path, dtype=str, na_filter=False)
        assert isinstance(raw, pd.DataFrame)
        total_rows = len(raw)
        raw.columns = raw.columns.str.strip()

        # ── Detect & normalise format ────────────────────────────────
        cols = set(raw.columns)
        is_udiff = cols.issuperset(UDIFF_COLUMNS)
        is_legacy = cols.issuperset(LEGACY_CM_COLUMNS)

        if is_legacy:
            logger.info("Detected legacy bhavcopy format for %s", path.name)
            raw = raw.rename(columns=LEGACY_TO_UDIFF)
            raw["FinInstrmTp"] = "STK"
            raw["FinInstrmNm"] = ""
            raw["ISIN"] = ""
            raw["TtlNbOfTxsExctd"] = "0"
            raw["SttlmPric"] = raw["ClsPric"]  # close price as VWAP proxy

            # Legacy TIMESTAMP is DD-Mon-YYYY (e.g. "3-JAN-2005")
            raw["TradDt"] = raw["TradDt"].map(
                lambda v: datetime.strptime(v.strip(), "%d-%b-%Y").date().isoformat()
            )
        elif not is_udiff:
            missing_udiff = sorted(UDIFF_COLUMNS - cols)
            missing_legacy = sorted(LEGACY_CM_COLUMNS - cols)
            msg = (
                f"CM bhavcopy {path.name!r} unknown format. "
                f"Missing UDiFF columns: {missing_udiff}. "
                f"Missing legacy columns: {missing_legacy}."
            )
            raise ValueError(msg)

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
            # TradDt is ISO-8601 in both formats after normalisation
            dt = self._parse_date_iso(filtered["TradDt"].iloc[0])
            assert dt is not None, "Trade date column is empty or invalid"
            trade_date_val = dt

        # ── Build typed DataFrame ──────────────────────────────────────
        result = pd.DataFrame()
        result["symbol"] = filtered["TckrSymb"].str.strip()
        result["trade_date"] = trade_date_val

        for src_col, tgt_col in [
            ("OpnPric", "open"),
            ("HghPric", "high"),
            ("LwPric", "low"),
            ("ClsPric", "close"),
            ("PrvsClsgPric", "prev_close"),
            ("LastPric", "last_price"),
            ("SttlmPric", "vwap"),
        ]:
            result[tgt_col] = to_decimal(filtered[src_col])

        result["volume"] = to_int(filtered["TtlTradgVol"])
        result["turnover"] = to_decimal(filtered["TtlTrfVal"])
        result["trades"] = to_int(filtered["TtlNbOfTxsExctd"])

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
