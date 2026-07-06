from datetime import date, datetime
from decimal import Decimal
from typing import Final

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class IndexSnapshot(Base):
    """
    One row per index per trading day — NSE index close data.

    Sourced from ``INDEX_SNAPSHOT`` (``ind_close_all_*.csv``).
    Covers NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY, and sectoral indices.
    """

    __tablename__: Final = "index_snapshot"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    index_name: Mapped[str] = mapped_column(String(60), nullable=False)
    open: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    high: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    low: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    close: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    prev_close: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    change_pts: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    change_pct: Mapped[Decimal] = mapped_column(Numeric(8, 4))
    volume: Mapped[int] = mapped_column(BigInteger)
    turnover: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    pe_ratio: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    pb_ratio: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    div_yield: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "trade_date", "index_name", name="uq_index_snapshot_date_name"
        ),
        Index("ix_index_snapshot_date_brin", "trade_date", postgresql_using="brin"),
    )

    def __repr__(self) -> str:
        return f"<IndexSnapshot {self.index_name} {self.trade_date}>"
