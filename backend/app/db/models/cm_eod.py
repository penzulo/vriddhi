from datetime import date, datetime
from decimal import Decimal
from typing import Final

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CmEod(Base):
    """
    One row per symbol per trading day — NSE cash market EoD bhavcopy.

    Maps to the UDiFF ``BhavCopy_NSE_CM_*`` CSV (and the legacy
    ``cmMMMyyyybhav.csv.zip`` for dates before 2024-07-01).

    The parser normalises column names from both formats into these fields.
    Non-EQ series (BE, BT, etc.) are filtered out by the parser; only the
    primary EQ series per symbol is stored here.
    """

    __tablename__: Final = "cm_eod"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    open: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    high: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    low: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    close: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    prev_close: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    last_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    vwap: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    volume: Mapped[int] = mapped_column(BigInteger)
    turnover: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    trades: Mapped[int] = mapped_column(Integer)
    delivery_qty: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    delivery_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    week52_high: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    week52_low: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    has_bulk_deal: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    has_block_deal: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    has_short_selling: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint("symbol", "trade_date", name="uq_cm_eod_symbol_date"),
        Index("ix_cm_eod_trade_date_brin", "trade_date", postgresql_using="brin"),
        Index("ix_cm_eod_symbol", "symbol"),
    )

    def __repr__(self) -> str:
        return f"<CmEod {self.symbol} {self.trade_date}>"
