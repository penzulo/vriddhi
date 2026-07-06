from datetime import date, datetime
from typing import Final

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Enum,
    Index,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import ParticipantType
from app.db.base import Base


class ParticipantOi(Base):
    """
    Aggregate F&O participant open-interest breakdown per trading day.

    Sourced from ``FO_PARTICIPANT_OI`` (``fao_participant_oi_*.csv``).
    One row per participant category per date — CLIENT, PRO, FII, DII.
    """

    __tablename__: Final = "fo_participant_oi"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    participant: Mapped[ParticipantType] = mapped_column(
        Enum(
            ParticipantType,
            name="participant_type_enum",
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
    )
    future_long: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    future_short: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    option_call_long: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    option_call_short: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    option_put_long: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    option_put_short: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    total_long: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    total_short: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "trade_date", "participant", name="uq_fo_participant_oi_date_type"
        ),
        Index("ix_fo_participant_oi_date_brin", "trade_date", postgresql_using="brin"),
    )

    def __repr__(self) -> str:
        return f"<ParticipantOi {self.trade_date} {self.participant.value}>"
