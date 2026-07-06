from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.core.enums import FileKey
from app.ingestion.parsers.cm_bhavcopy import CmBhavcopyParser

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
