from dataclasses import dataclass
from datetime import date

from pandas import DataFrame


@dataclass(frozen=True)
class ParseResult:
    trade_date: date
    df: DataFrame
    total_rows: int
    inserted_rows: int
    skipped_rows: int
    rejected_rows: int
    parse_seconds: float | None = None
