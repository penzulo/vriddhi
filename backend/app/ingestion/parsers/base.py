from abc import ABC, abstractmethod
from collections.abc import Sequence
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import ClassVar, Self

import pandas as pd

from app.core.enums import FileKey
from app.ingestion.parsers.models import ParseResult


class BaseParser(ABC):
    """Abstract base for all NSE file parsers.

    Each subclass handles exactly one ``FileKey`` (or a small group of
    structurally identical keys) and produces a ``pd.DataFrame`` whose
    column names and types match the target database table.

    Subclasses **must** set the following class variables:

    * ``file_key`` — which ``FileKey`` this parser handles
    * ``expected_columns`` — the set of column names required in the
      source file (used for schema validation)
    * ``output_columns`` — the ordered list of column names in the
      returned DataFrame (must match the target table, in order)
    """

    file_key: ClassVar[FileKey]
    expected_columns: ClassVar[frozenset[str]]
    output_columns: ClassVar[Sequence[str]]

    @abstractmethod
    async def parse(
        self: Self, path: Path, *, trade_date: date | None = None
    ) -> ParseResult:
        """Parse a downloaded NSE file into a typed DataFrame.

        Parameters
        ----------
        path:
            Absolute path to the file on disk.  The caller is responsible
            for extracting ZIPs before calling ``parse()`` — this method
            expects the actual CSV / JSON / DAT file.

        trade_date:
            Explicit trade date override.  When ``None`` the parser
            extracts the date from the file content (e.g.  the ``TradDt``
            column in UDiFF bhavcopies).

        Returns
        -------
        ParseResult
            Container with the trade date, typed DataFrame, and row counts
            (total, inserted, skipped, rejected).
        """
        ...

    # ------------------------------------------------------------------
    # Shared type-coercion helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_decimal(val: object) -> Decimal | None:
        if val is None:
            return None
        s = str(val).strip()
        if not s:
            return None
        try:
            return Decimal(s)
        except InvalidOperation:
            return None

    @staticmethod
    def _parse_int(val: object) -> int | None:
        if val is None:
            return None
        s = str(val).strip()
        if not s:
            return None
        try:
            return int(Decimal(s))
        except InvalidOperation, ValueError, OverflowError:
            return None

    @staticmethod
    def _parse_date_iso(val: object) -> date | None:
        if val is None:
            return None
        s = str(val).strip()
        if not s:
            return None
        try:
            return date.fromisoformat(s)
        except ValueError, TypeError:
            return None


# ---------------------------------------------------------------------------
# Shared Series-level coercion helpers
# ---------------------------------------------------------------------------


def to_decimal(col: pd.Series) -> pd.Series:
    """Parse a string Series into ``Decimal`` objects (``object`` dtype)."""
    numeric = pd.to_numeric(col.str.strip(), errors="coerce")
    return numeric.map(lambda x: Decimal(str(x)) if pd.notna(x) else None)


def to_int(col: pd.Series) -> pd.Series:
    """Parse a string Series into ``int``, filling unparseable values with 0."""
    numeric = pd.to_numeric(col.str.strip(), errors="coerce")
    return numeric.fillna(0).astype(int)
