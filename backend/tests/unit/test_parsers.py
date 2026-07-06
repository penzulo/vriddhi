from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.core.enums import FileKey, OptionType, ParticipantType
from app.ingestion.parsers.cm_bhavcopy import CmBhavcopyParser
from app.ingestion.parsers.fo_bhavcopy import FoBhavcopyParser
from app.ingestion.parsers.index_snapshot import IndexSnapshotParser
from app.ingestion.parsers.participant_oi import ParticipantOiParser

EQ_STK_ROW = "RELIANCE,RELIANCE INDUSTRIES LTD,STK,EQ,INE002A01018,2026-03-06,1230.50,1250.00,1225.00,1245.75,1244.00,1235.00,15000,2500000,3100000000.00,1245.00"
BE_ROW = "SOMEBE,SOMETHING BE,STK,BE,INEXXX01010,2026-03-06,100.00,105.00,99.00,103.50,103.00,102.00,500,100000,10350000.00,103.00"
ETF_ROW = "SOMETF,SOMETHING ETF,ETF,EQ,INEYYY01010,2026-03-06,200.00,205.00,199.00,203.50,203.00,202.00,300,50000,10175000.00,203.00"

HEADER = "TckrSymb,FinInstrmNm,FinInstrmTp,SctySrs,ISIN,TradDt,OpnPric,HghPric,LwPric,ClsPric,LastPric,PrvsClsgPric,TtlNbOfTxsExctd,TtlTradgVol,TtlTrfVal,SttlmPric"

VALID_CSV = "\n".join([HEADER, EQ_STK_ROW, BE_ROW, ETF_ROW])

FULL_CSV = "\n".join(
    [
        HEADER,
        EQ_STK_ROW,
        "TCS,TCS LTD,STK,EQ,INE467B01029,2026-03-06,3500.00,3520.00,3480.00,3510.50,3510.00,3495.00,8000,500000,1755000000.00,3510.00",
        "HDFCBANK,HDFC BANK LTD,STK,EQ,INE040A01034,2026-03-06,1600.00,1620.00,1595.00,1615.25,1615.00,1605.00,12000,1800000,2900000000.00,1615.00",
        BE_ROW,
    ]
)


def _write_csv(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "bhavcopy.csv"
    path.write_text(content, encoding="utf-8")
    return path


class TestCmBhavcopyParser:
    """Unit tests for ``CmBhavcopyParser``."""

    async def test_parse_valid_csv(self, tmp_path: Path) -> None:
        path = _write_csv(tmp_path, FULL_CSV)
        result = await CmBhavcopyParser().parse(path)

        assert result.trade_date == date(2026, 3, 6)
        assert result.total_rows == 4
        assert result.inserted_rows == 3
        assert result.skipped_rows == 1
        assert result.rejected_rows == 0
        assert list(result.df.columns) == CmBhavcopyParser.output_columns
        assert len(result.df) == 3

    async def test_parse_schema_mismatch(self, tmp_path: Path) -> None:
        csv = FULL_CSV.replace("ClsPric,", "")
        path = _write_csv(tmp_path, csv)
        with pytest.raises(ValueError, match="missing columns"):
            await CmBhavcopyParser().parse(path)

    async def test_parse_empty_result(self, tmp_path: Path) -> None:
        """All rows filtered out — no EQ/STK rows."""
        csv = HEADER + "\n" + BE_ROW + "\n" + ETF_ROW
        path = _write_csv(tmp_path, csv)
        result = await CmBhavcopyParser().parse(path)

        assert result.total_rows == 2
        assert result.inserted_rows == 0
        assert result.skipped_rows == 2
        assert result.df.empty

    async def test_parse_trade_date_override(self, tmp_path: Path) -> None:
        path = _write_csv(tmp_path, VALID_CSV)
        expected = date(2025, 1, 1)
        result = await CmBhavcopyParser().parse(path, trade_date=expected)

        assert result.trade_date == expected
        assert (result.df["trade_date"] == expected).all()

    async def test_parse_empty_symbols_rejected(self, tmp_path: Path) -> None:
        """Row with blank symbol is rejected."""
        bad_row = EQ_STK_ROW.replace("RELIANCE", "ZOMATO")
        bad_row = bad_row.replace("ZOMATO,", ",")  # blank the symbol field
        csv = HEADER + "\n" + bad_row
        path = _write_csv(tmp_path, csv)
        result = await CmBhavcopyParser().parse(path)

        assert result.rejected_rows == 1
        assert result.inserted_rows == 0

    async def test_parse_null_close_rejected(self, tmp_path: Path) -> None:
        """Row with empty ClsPric is rejected."""
        row = EQ_STK_ROW.replace("1245.75", "")
        csv = HEADER + "\n" + row + "\n" + BE_ROW
        path = _write_csv(tmp_path, csv)
        result = await CmBhavcopyParser().parse(path)

        assert result.total_rows == 2
        assert result.rejected_rows == 1
        assert result.inserted_rows == 0

    async def test_parse_invalid_numeric_does_not_reject(self, tmp_path: Path) -> None:
        """\"N/A\" in a price column becomes None but row is kept."""
        row = EQ_STK_ROW.replace("1230.50", "N/A")
        csv = HEADER + "\n" + row + "\n"
        path = _write_csv(tmp_path, csv)
        result = await CmBhavcopyParser().parse(path)

        assert result.inserted_rows == 1
        assert result.rejected_rows == 0
        assert result.df["open"].iloc[0] is None

    async def test_parse_output_values(self, tmp_path: Path) -> None:
        path = _write_csv(tmp_path, FULL_CSV)
        result = await CmBhavcopyParser().parse(path)
        row = result.df.iloc[0]

        assert row["symbol"] == "RELIANCE"
        assert row["trade_date"] == date(2026, 3, 6)
        assert row["open"] == Decimal("1230.50")
        assert row["high"] == Decimal("1250.00")
        assert row["low"] == Decimal("1225.00")
        assert row["close"] == Decimal("1245.75")
        assert row["prev_close"] == Decimal("1235.00")
        assert row["last_price"] == Decimal("1244.00")
        assert row["vwap"] == Decimal("1245.00")
        assert row["volume"] == 2500000
        assert row["turnover"] == Decimal("3100000000.00")
        assert row["trades"] == 15000

    async def test_parse_file_key(self) -> None:
        assert CmBhavcopyParser.file_key == FileKey.CM_BHAVCOPY_UDIFF


# ── FO Bhavcopy ─────────────────────────────────────────────────────────

FO_HEADER = (
    "TckrSymb,FinInstrmTp,TradDt,ExpryDt,OptionTp,StrikePric,"
    "OpnPric,HghPric,LwPric,ClsPric,PrvsClsgPric,UndrlyngPric,"
    "SttlmPric,TtlTradgVol,TtlTrfVal,OpnIntrst,ChngInOpnIntrst,"
    "SpanMarginMny,ExpMarginMny"
)

FO_FUT_ROW = (
    "NIFTY,FUTIDX,2026-03-06,2026-04-30,,0,"
    "22000.00,22100.00,21900.00,22050.00,21980.00,22000.00,"
    "22050.00,500000,11000000000.00,100000,5000,1000000.00,500000.00"
)

FO_OPT_ROW = (
    "RELIANCE,OPTSTK,2026-03-06,2026-04-30,CE,2500.00,"
    "150.00,160.00,145.00,155.00,148.00,2200.00,"
    "155.00,100000,15500000.00,50000,-2000,800000.00,400000.00"
)

FO_VALID_CSV = "\n".join([FO_HEADER, FO_FUT_ROW, FO_OPT_ROW])


def _write_fo_csv(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "fo_bhavcopy.csv"
    path.write_text(content, encoding="utf-8")
    return path


class TestFoBhavcopyParser:
    async def test_parse_valid_csv(self, tmp_path: Path) -> None:
        path = _write_fo_csv(tmp_path, FO_VALID_CSV)
        result = await FoBhavcopyParser().parse(path)

        assert result.trade_date == date(2026, 3, 6)
        assert result.total_rows == 2
        assert result.inserted_rows == 2
        assert result.skipped_rows == 0
        assert result.rejected_rows == 0
        assert list(result.df.columns) == FoBhavcopyParser.output_columns
        assert len(result.df) == 2

    async def test_parse_schema_mismatch(self, tmp_path: Path) -> None:
        csv = FO_VALID_CSV.replace("OpnPric,", "")
        path = _write_fo_csv(tmp_path, csv)
        with pytest.raises(ValueError, match="missing columns"):
            await FoBhavcopyParser().parse(path)

    async def test_parse_trade_date_override(self, tmp_path: Path) -> None:
        path = _write_fo_csv(tmp_path, FO_VALID_CSV)
        expected = date(2025, 6, 15)
        result = await FoBhavcopyParser().parse(path, trade_date=expected)

        assert result.trade_date == expected
        assert (result.df["trade_date"] == expected).all()

    async def test_parse_empty_symbol_rejected(self, tmp_path: Path) -> None:
        bad_row = FO_FUT_ROW.replace("NIFTY,", ",")
        csv = FO_HEADER + "\n" + bad_row
        path = _write_fo_csv(tmp_path, csv)
        result = await FoBhavcopyParser().parse(path)

        assert result.rejected_rows == 1
        assert result.inserted_rows == 0

    async def test_parse_null_close_rejected(self, tmp_path: Path) -> None:
        row = FO_FUT_ROW.replace("22050.00,21980.00", ",21980.00")
        csv = FO_HEADER + "\n" + row
        path = _write_fo_csv(tmp_path, csv)
        result = await FoBhavcopyParser().parse(path)

        assert result.rejected_rows == 1
        assert result.inserted_rows == 0

    async def test_parse_output_values(self, tmp_path: Path) -> None:
        path = _write_fo_csv(tmp_path, FO_VALID_CSV)
        result = await FoBhavcopyParser().parse(path)

        fut = result.df[result.df["symbol"] == "NIFTY"].iloc[0]
        assert fut["option_type"] is None
        assert fut["strike_price"] == Decimal("0")
        assert fut["instrument_type"] == "FUTIDX"
        assert fut["expiry_date"] == date(2026, 4, 30)
        assert fut["open"] == Decimal("22000.00")
        assert fut["high"] == Decimal("22100.00")
        assert fut["low"] == Decimal("21900.00")
        assert fut["close"] == Decimal("22050.00")
        assert fut["settle_price"] == Decimal("22050.00")
        assert fut["volume"] == 500000
        assert fut["turnover"] == Decimal("11000000000.00")
        assert fut["open_interest"] == 100000
        assert fut["oi_change"] == 5000
        assert fut["underlying_close"] == Decimal("22000.00")
        assert fut["span_margin"] == Decimal("1000000.00")
        assert fut["exposure_margin"] == Decimal("500000.00")

        opt = result.df[result.df["symbol"] == "RELIANCE"].iloc[0]
        assert opt["option_type"] == OptionType.CE
        assert opt["strike_price"] == Decimal("2500.00")
        assert opt["instrument_type"] == "OPTSTK"

    async def test_parse_file_key(self) -> None:
        assert FoBhavcopyParser.file_key == FileKey.FO_BHAVCOPY_UDIFF


# ── Participant OI ──────────────────────────────────────────────────────

POI_HEADER = (
    "Date,Participant Type,Future Long,Future Short,"
    "Option Call Long,Option Call Short,Option Put Long,"
    "Option Put Short,Total Long,Total Short"
)

POI_FII = (
    "2026-03-06,FII,100000,50000,20000,15000,10000,8000,130000,73000"
)
POI_DII = (
    "2026-03-06,DII,80000,40000,15000,10000,12000,9000,107000,59000"
)
POI_PRO = (
    "2026-03-06,PRO,50000,30000,8000,6000,5000,4000,63000,40000"
)
POI_CLIENT = (
    "2026-03-06,CLIENT,40000,20000,10000,8000,7000,5000,57000,33000"
)

POI_VALID_CSV = "\n".join([POI_HEADER, POI_FII, POI_DII, POI_PRO, POI_CLIENT])


def _write_poi_csv(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "participant_oi.csv"
    path.write_text(content, encoding="utf-8")
    return path


class TestParticipantOiParser:
    async def test_parse_valid_csv(self, tmp_path: Path) -> None:
        path = _write_poi_csv(tmp_path, POI_VALID_CSV)
        result = await ParticipantOiParser().parse(path)

        assert result.trade_date == date(2026, 3, 6)
        assert result.total_rows == 4
        assert result.inserted_rows == 4
        assert result.skipped_rows == 0
        assert result.rejected_rows == 0
        assert list(result.df.columns) == ParticipantOiParser.output_columns
        assert len(result.df) == 4

    async def test_parse_schema_mismatch(self, tmp_path: Path) -> None:
        csv = POI_VALID_CSV.replace("Future Long,", "")
        path = _write_poi_csv(tmp_path, csv)
        with pytest.raises(ValueError, match="missing columns"):
            await ParticipantOiParser().parse(path)

    async def test_parse_trade_date_override(self, tmp_path: Path) -> None:
        path = _write_poi_csv(tmp_path, POI_VALID_CSV)
        expected = date(2025, 12, 1)
        result = await ParticipantOiParser().parse(path, trade_date=expected)

        assert result.trade_date == expected
        assert (result.df["trade_date"] == expected).all()

    async def test_parse_invalid_participant_rejected(self, tmp_path: Path) -> None:
        bad_row = "2026-03-06,UNKNOWN,0,0,0,0,0,0,0,0"
        csv = POI_HEADER + "\n" + bad_row
        path = _write_poi_csv(tmp_path, csv)
        result = await ParticipantOiParser().parse(path)

        assert result.rejected_rows == 1
        assert result.inserted_rows == 0

    async def test_parse_output_values(self, tmp_path: Path) -> None:
        path = _write_poi_csv(tmp_path, POI_VALID_CSV)
        result = await ParticipantOiParser().parse(path)

        fii = result.df[result.df["participant"] == ParticipantType.FII].iloc[0]
        assert fii["future_long"] == 100000
        assert fii["future_short"] == 50000
        assert fii["option_call_long"] == 20000
        assert fii["option_call_short"] == 15000
        assert fii["option_put_long"] == 10000
        assert fii["option_put_short"] == 8000
        assert fii["total_long"] == 130000
        assert fii["total_short"] == 73000

        dii = result.df[result.df["participant"] == ParticipantType.DII].iloc[0]
        assert dii["future_long"] == 80000

    async def test_parse_file_key(self) -> None:
        assert ParticipantOiParser.file_key == FileKey.FO_PARTICIPANT_OI


# ── Index Snapshot ──────────────────────────────────────────────────────

IDX_HEADER = (
    "Index Name,Open Index Value,High Index Value,Low Index Value,"
    "Closing Index Value,Previous Close,Change,Change%,"
    "Volume,Turnover,P/E,P/B,Div Yield"
)

IDX_NIFTY = (
    "NIFTY 50,22000.00,22100.00,21900.00,22050.00,21980.00,"
    "70.00,0.32,500000000,110000000000.00,22.50,3.80,1.20"
)

IDX_BANK = (
    "BANKNIFTY,48000.00,48500.00,47800.00,48300.00,48200.00,"
    "100.00,0.21,200000000,96000000000.00,18.50,2.90,0.80"
)

IDX_VALID_CSV = "\n".join([IDX_HEADER, IDX_NIFTY, IDX_BANK])


def _write_idx_csv(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "index_snapshot.csv"
    path.write_text(content, encoding="utf-8")
    return path


class TestIndexSnapshotParser:
    async def test_parse_valid_csv(self, tmp_path: Path) -> None:
        path = _write_idx_csv(tmp_path, IDX_VALID_CSV)
        result = await IndexSnapshotParser().parse(
            path, trade_date=date(2026, 3, 6)
        )

        assert result.trade_date == date(2026, 3, 6)
        assert result.total_rows == 2
        assert result.inserted_rows == 2
        assert result.skipped_rows == 0
        assert result.rejected_rows == 0
        assert list(result.df.columns) == IndexSnapshotParser.output_columns
        assert len(result.df) == 2

    async def test_parse_requires_trade_date(self, tmp_path: Path) -> None:
        path = _write_idx_csv(tmp_path, IDX_VALID_CSV)
        with pytest.raises(ValueError, match="trade_date is required"):
            await IndexSnapshotParser().parse(path)

    async def test_parse_schema_mismatch(self, tmp_path: Path) -> None:
        csv = IDX_VALID_CSV.replace("Closing Index Value,", "")
        path = _write_idx_csv(tmp_path, csv)
        with pytest.raises(ValueError, match="missing columns"):
            await IndexSnapshotParser().parse(
                path, trade_date=date(2026, 3, 6)
            )

    async def test_parse_empty_name_rejected(self, tmp_path: Path) -> None:
        bad_row = IDX_NIFTY.replace("NIFTY 50,", ",")
        csv = IDX_HEADER + "\n" + bad_row
        path = _write_idx_csv(tmp_path, csv)
        result = await IndexSnapshotParser().parse(
            path, trade_date=date(2026, 3, 6)
        )

        assert result.rejected_rows == 1
        assert result.inserted_rows == 0

    async def test_parse_null_close_rejected(self, tmp_path: Path) -> None:
        row = IDX_NIFTY.replace("22050.00,21980.00", ",21980.00")
        csv = IDX_HEADER + "\n" + row
        path = _write_idx_csv(tmp_path, csv)
        result = await IndexSnapshotParser().parse(
            path, trade_date=date(2026, 3, 6)
        )

        assert result.rejected_rows == 1
        assert result.inserted_rows == 0

    async def test_parse_output_values(self, tmp_path: Path) -> None:
        path = _write_idx_csv(tmp_path, IDX_VALID_CSV)
        result = await IndexSnapshotParser().parse(
            path, trade_date=date(2026, 3, 6)
        )

        row = result.df[result.df["index_name"] == "NIFTY 50"].iloc[0]
        assert row["open"] == Decimal("22000.00")
        assert row["high"] == Decimal("22100.00")
        assert row["low"] == Decimal("21900.00")
        assert row["close"] == Decimal("22050.00")
        assert row["prev_close"] == Decimal("21980.00")
        assert row["change_pts"] == Decimal("70.00")
        assert row["change_pct"] == Decimal("0.32")
        assert row["volume"] == 500000000
        assert row["turnover"] == Decimal("110000000000.00")
        assert row["pe_ratio"] == Decimal("22.50")
        assert row["pb_ratio"] == Decimal("3.80")
        assert row["div_yield"] == Decimal("1.20")

    async def test_parse_file_key(self) -> None:
        assert IndexSnapshotParser.file_key == FileKey.INDEX_SNAPSHOT
