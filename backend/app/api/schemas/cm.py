from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class CmSymbolsResponse(BaseModel):
    """
    Sorted list of all distinct CM equity symbols in ``cm_eod``.

    Clients should cache this response aggressively (e.g. 1 hour on the
    frontend) — listed equity symbols change infrequently.
    """

    symbols: Annotated[
        list[str],
        Field(
            description="Alphabetically sorted list of distinct CM equity symbols.",
            examples=[["360ONE", "AARTIIND", "ABB", "ABBOTINDIA"]],
        ),
    ]


class CmEodRow(BaseModel):
    """
    One row per symbol per trading day — NSE cash market EoD bhavcopy.

    Maps to the UDiFF ``BhavCopy_NSE_CM_*`` CSV (and the legacy
    ``cmMMMyyyybhav.csv.zip`` for dates before 2024-07-01).

    Only the primary EQ series per symbol is stored here; non-EQ series
    (BE, BT, etc.) are filtered out by the parser.
    """

    model_config = ConfigDict(from_attributes=True)

    symbol: Annotated[
        str,
        Field(
            description="Trading symbol of the scrip (e.g. RELIANCE, TCS, HDFCBANK).",
            max_length=20,
            examples=["RELIANCE", "TCS", "HDFCBANK"],
        ),
    ]
    trade_date: Annotated[
        date,
        Field(
            description="Date on which this data was recorded (trading session date).",
            examples=["2026-07-06"],
        ),
    ]
    open: Annotated[
        Decimal,
        Field(
            description="Opening price of the scrip for the trading session.",
            ge=0,
            examples=[2520.50, 185.75],
        ),
    ]
    high: Annotated[
        Decimal,
        Field(
            description="Highest price traded during the session.",
            ge=0,
            examples=[2545.00, 188.20],
        ),
    ]
    low: Annotated[
        Decimal,
        Field(
            description="Lowest price traded during the session.",
            ge=0,
            examples=[2500.10, 183.90],
        ),
    ]
    close: Annotated[
        Decimal | None,
        Field(
            default=None,
            description="Closing price of the scrip. May be None if no trade occurred.",
            ge=0,
            examples=[2530.75],
        ),
    ] = None
    prev_close: Annotated[
        Decimal,
        Field(
            description="Previous trading session's closing price.",
            ge=0,
            examples=[2510.30],
        ),
    ]
    last_price: Annotated[
        Decimal,
        Field(
            description="Last traded price at the end of the session.",
            ge=0,
            examples=[2530.75],
        ),
    ]
    vwap: Annotated[
        Decimal,
        Field(
            description="Volume-weighted average price for the session.",
            ge=0,
            examples=[2522.40],
        ),
    ]
    volume: Annotated[
        int,
        Field(
            description="Total number of shares traded during the session.",
            ge=0,
            examples=[5000000, 12500000],
        ),
    ]
    turnover: Annotated[
        Decimal,
        Field(
            description="Total turnover in lakhs (₹) for the session.",
            ge=0,
            examples=[12618945.50, 5632100.00],
        ),
    ]
    trades: Annotated[
        int,
        Field(
            description="Number of trades executed during the session.",
            ge=0,
            examples=[45000, 128000],
        ),
    ]
    delivery_qty: Annotated[
        int,
        Field(
            description="Quantity delivered (actual settlement) for the session.",
            ge=0,
            examples=[2500000, 8750000],
        ),
    ]
    delivery_pct: Annotated[
        Decimal | None,
        Field(
            default=None,
            description=(
                "Delivery quantity as a percentage of total traded volume. "
                "Higher values indicate genuine investment interest; "
                "lower values suggest speculative activity."
            ),
            ge=0,
            le=100,
            examples=[45.25, 78.10],
        ),
    ] = None
    week52_high: Annotated[
        Decimal | None,
        Field(
            default=None,
            description="52-week high price of the scrip.",
            ge=0,
            examples=[3200.00],
        ),
    ] = None
    week52_low: Annotated[
        Decimal | None,
        Field(
            default=None,
            description="52-week low price of the scrip.",
            ge=0,
            examples=[1800.00],
        ),
    ] = None
    has_bulk_deal: Annotated[
        bool,
        Field(
            description="Whether a bulk deal was reported for this scrip on this date.",
            examples=[False, True],
        ),
    ]
    has_block_deal: Annotated[
        bool,
        Field(
            description="Whether a block deal was reported for this scrip on this date.",
            examples=[False],
        ),
    ]
    has_short_selling: Annotated[
        bool,
        Field(
            description=(
                "Whether short selling activity was reported for this scrip "
                "on this date."
            ),
            examples=[False],
        ),
    ]
