from datetime import date, datetime
from decimal import Decimal
from typing import Final

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum,
    Index,
    Numeric,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import OptionType
from app.db.base import Base


class FoEod(Base):
    """
    One row per symbol/expiry per trading day — NSE F&O EoD bhavcopy.

    Maps to the UDiFF ``BhavCopy_NSE_FO_*`` CSV (and the legacy
    ``foMMMyyyybhav.csv.zip`` for dates before 2024-07-01).

    Futures rows have ``option_type = NULL`` and ``strike_price = 0``.
    Options rows have ``option_type = CE | PE`` and a valid ``strike_price``.
    """

    __tablename__: Final = "fo_eod"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    # NSE leaves XpryDt empty for some contracts (e.g. SGB futures).
    # Migration cafc188b2205 made this nullable to avoid NotNullViolationError.
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    option_type: Mapped[OptionType | None] = mapped_column(
        Enum(
            OptionType,
            name="option_type_enum",
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=True,
    )
    # strike_price is NULL for futures in raw NSE data; parser fillna(0).
    # Migration 97e79cf1c035 made the column nullable as a safety net.
    strike_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=True)
    instrument_type: Mapped[str | None] = mapped_column(String(8), nullable=True)
    open: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    high: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    low: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    close: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    settle_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    prev_close: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    volume: Mapped[int] = mapped_column(BigInteger)
    turnover: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    open_interest: Mapped[int] = mapped_column(BigInteger)
    oi_change: Mapped[int] = mapped_column(BigInteger)
    underlying_close: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    span_margin: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    exposure_margin: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    is_in_ban: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        Index("ix_fo_eod_trade_date_brin", "trade_date", postgresql_using="brin"),
        Index(
            "ix_fo_eod_symbol_date_expiry",
            "symbol",
            "trade_date",
            "expiry_date",
        ),
    )

    @property
    def total_margin(self) -> Decimal | None:
        if self.span_margin is not None and self.exposure_margin is not None:
            return self.span_margin + self.exposure_margin
        return None

    def __repr__(self) -> str:
        opt = f" {self.option_type.value}" if self.option_type else ""
        return f"<FoEod {self.symbol}{opt} {self.strike_price} {self.trade_date}>"
