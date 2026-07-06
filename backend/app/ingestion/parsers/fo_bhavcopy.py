import asyncio
import logging
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import ClassVar, Final, override

import pandas as pd

from app.core.enums import FileKey, OptionType
from app.ingestion.parsers.base import BaseParser, to_decimal, to_int
from app.ingestion.parsers.models import ParseResult

logger = logging.getLogger(__name__)

FO_EXPECTED: Final[frozenset[str]] = frozenset(
    {
        "TckrSymb",
        "FinInstrmTp",
        "TradDt",
        "XpryDt",
        "OptnTp",
        "StrkPric",
        "OpnPric",
        "HghPric",
        "LwPric",
        "ClsPric",
        "PrvsClsgPric",
        "UndrlygPric",
        "SttlmPric",
        "TtlTradgVol",
        "TtlTrfVal",
        "OpnIntrst",
        "ChngInOpnIntrst",
    }
)

FO_OUTPUT: Final[Sequence[str]] = [
    "symbol",
    "trade_date",
    "expiry_date",
    "option_type",
    "strike_price",
    "instrument_type",
    "open",
    "high",
    "low",
    "close",
    "settle_price",
    "prev_close",
    "volume",
    "turnover",
    "open_interest",
    "oi_change",
    "underlying_close",
    "span_margin",
    "exposure_margin",
]


INSTRUMENT_TYPE_MAP: Final[dict[str, str]] = {
    "STF": "FUTSTK",
    "IDF": "FUTIDX",
    "STO": "OPTSTK",
    "IDO": "OPTIDX",
}


class FoBhavcopyParser(BaseParser):
    file_key: ClassVar[FileKey] = FileKey.FO_BHAVCOPY_UDIFF
    expected_columns: ClassVar[frozenset[str]] = FO_EXPECTED
    output_columns: ClassVar[Sequence[str]] = FO_OUTPUT

    @override
    async def parse(
        self,
        path: Path,
        *,
        trade_date: date | None = None,
    ) -> ParseResult:
        logger.info("Parsing FO bhavcopy: %s", path.name)

        raw = await asyncio.to_thread(pd.read_csv, path, dtype=str, na_filter=False)
        assert isinstance(raw, pd.DataFrame)
        total_rows = len(raw)

        missing = self.expected_columns - set(raw.columns)
        if missing:
            msg = f"FO bhavcopy {path.name!r} missing columns: {missing}"
            raise ValueError(msg)

        trade_date_val: date
        if trade_date is not None:
            trade_date_val = trade_date
        else:
            dt = self._parse_date_iso(raw["TradDt"].iloc[0])
            assert dt is not None, "Trade date column is empty or invalid"
            trade_date_val = dt

        result = pd.DataFrame()
        result["symbol"] = raw["TckrSymb"].str.strip()
        result["trade_date"] = trade_date_val
        result["expiry_date"] = raw["XpryDt"].map(self._parse_date_iso)

        opt_raw = raw["OptnTp"].str.strip()
        result["option_type"] = pd.Series(
            [OptionType(v) if v in ("CE", "PE") else None for v in opt_raw],
            dtype=object,
        )
        # TODO: NSE leaves StrkPric empty for futures, making to_decimal()
        #       return None — but fo_eod.strike_price is NOT NULL.
        #       Need to fillna(Decimal("0")) or adjust the DB schema.
        #       See also: copy_dataframe() in app/db/bulk.py
        result["strike_price"] = to_decimal(raw["StrkPric"])
        result["instrument_type"] = (
            raw["FinInstrmTp"].str.strip().map(INSTRUMENT_TYPE_MAP.get)
        )

        for src_col, tgt_col in [
            ("OpnPric", "open"),
            ("HghPric", "high"),
            ("LwPric", "low"),
            ("ClsPric", "close"),
            ("SttlmPric", "settle_price"),
            ("PrvsClsgPric", "prev_close"),
        ]:
            result[tgt_col] = to_decimal(raw[src_col])

        result["volume"] = to_int(raw["TtlTradgVol"])
        result["turnover"] = to_decimal(raw["TtlTrfVal"])
        result["open_interest"] = to_int(raw["OpnIntrst"])
        result["oi_change"] = to_int(raw["ChngInOpnIntrst"])
        result["underlying_close"] = to_decimal(raw["UndrlygPric"])
        result["span_margin"] = None
        result["exposure_margin"] = None

        empty_symbol = result["symbol"] == ""
        null_close = result["close"].isna()
        reject_mask = empty_symbol | null_close
        rejected_rows = int(reject_mask.sum())

        clean = result[~reject_mask].copy()
        clean = clean[self.output_columns]
        inserted_rows = len(clean)

        logger.info(
            "FO bhavcopy %s — %d raw rows, %d inserted, %d rejected",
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
