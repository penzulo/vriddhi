from datetime import date
from typing import Final, override

from sqlalchemy import (
    Boolean,
    Date,
    Enum,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import HolidaySource
from app.db.base import Base


class TradingDay(Base):
    """
    One row per calendar date from 2005-01-01 to ~2 years ahead.
    The backfill script and the scheduler both query this table —
    never derive trading days from Python logic at runtime.
    """

    __tablename__: Final = "trading_days"

    trade_date: Mapped[date] = mapped_column(Date, primary_key=True)
    is_trading_day: Mapped[bool] = mapped_column(Boolean, nullable=False, index=True)
    holiday_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    cm_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    fo_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    cd_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_muhurat: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source: Mapped[HolidaySource] = mapped_column(
        Enum(
            HolidaySource,
            name="holiday_source_enum",
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
    )

    # Year is a generated/denormalised column — useful for the
    # annual refresh query: "give me all 2026 rows to patch"
    # without parsing the date. In Postgres you'd use a GENERATED
    # ALWAYS column; in SQLAlchemy we compute it in the seeder.
    year: Mapped[int] = mapped_column(SmallInteger, nullable=False)

    __table_args__ = (
        Index("ix_trading_days_year_is_trading", "year", "is_trading_day"),
        UniqueConstraint("trade_date", name="uq_trading_days_trade_date"),
    )

    @override
    def __repr__(self) -> str:
        flag = "OPEN" if self.is_trading_day else f"CLOSED ({self.holiday_name})"
        return f"<TradingDay> {self.trade_date} {flag}"
