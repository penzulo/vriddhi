from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class IndexSnapshotRow(BaseModel):
    """
    One row per index per trading day — NSE index close data.

    Sourced from ``INDEX_SNAPSHOT`` (``ind_close_all_*.csv``).
    Covers NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY, and sectoral indices.
    """

    model_config = ConfigDict(from_attributes=True)

    trade_date: Annotated[
        date,
        Field(
            description="Trading date for this index snapshot.",
            examples=["2026-07-06"],
        ),
    ]
    index_name: Annotated[
        str,
        Field(
            description=(
                "Name of the index (e.g. NIFTY 50, BANK NIFTY, "
                "NIFTY FIN SERVICE, NIFTY MIDCP 100)."
            ),
            max_length=60,
            examples=["NIFTY 50", "BANK NIFTY", "NIFTY MIDCP 100"],
        ),
    ]
    open: Annotated[
        Decimal | None,
        Field(
            default=None,
            description="Index opening value for the session.",
            ge=0,
            examples=[18500.50, 24500.00],
        ),
    ] = None
    high: Annotated[
        Decimal | None,
        Field(
            default=None,
            description="Index high value during the session.",
            ge=0,
            examples=[18620.30, 24650.80],
        ),
    ] = None
    low: Annotated[
        Decimal | None,
        Field(
            default=None,
            description="Index low value during the session.",
            ge=0,
            examples=[18390.10, 24320.40],
        ),
    ] = None
    close: Annotated[
        Decimal | None,
        Field(
            default=None,
            description=(
                "Index closing value for the session.  May be ``None`` if "
                "the index did not trade or if data is unavailable."
            ),
            ge=0,
            examples=[18580.25, 24510.60],
        ),
    ] = None
    prev_close: Annotated[
        Decimal,
        Field(
            description="Previous trading session's index closing value.",
            ge=0,
            examples=[18450.30],
        ),
    ]
    change_pts: Annotated[
        Decimal | None,
        Field(
            default=None,
            description="Absolute point change from the previous close.",
            examples=[129.95, -45.60],
        ),
    ] = None
    change_pct: Annotated[
        Decimal | None,
        Field(
            default=None,
            description="Percentage change from the previous close.",
            examples=[0.70, -0.25],
        ),
    ] = None
    volume: Annotated[
        int,
        Field(
            description="Total traded volume across all index constituents.",
            ge=0,
            examples=[250000000, 380000000],
        ),
    ]
    turnover: Annotated[
        Decimal | None,
        Field(
            default=None,
            description="Total turnover in crores (₹) for the session.",
            ge=0,
            examples=[125000.00, 198500.00],
        ),
    ] = None
    pe_ratio: Annotated[
        Decimal | None,
        Field(
            default=None,
            description="Price-to-earnings (P/E) ratio of the index.",
            ge=0,
            examples=[22.50, 18.75],
        ),
    ] = None
    pb_ratio: Annotated[
        Decimal | None,
        Field(
            default=None,
            description="Price-to-book (P/B) ratio of the index.",
            ge=0,
            examples=[4.20, 3.80],
        ),
    ] = None
    div_yield: Annotated[
        Decimal | None,
        Field(
            default=None,
            description="Dividend yield percentage of the index.",
            ge=0,
            examples=[1.25, 0.95],
        ),
    ] = None
