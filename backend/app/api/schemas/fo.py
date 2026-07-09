from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import OptionType, ParticipantType


class FoSymbolsResponse(BaseModel):
    """
    Sorted list of all distinct F&O symbols in ``fo_eod``.

    Clients should cache this response aggressively (e.g. 1 hour on the
    frontend) — the universe of F&O stocks changes at most once per month
    when NSE revises its F&O eligibility list.
    """

    symbols: Annotated[
        list[str],
        Field(
            description="Alphabetically sorted list of distinct F&O symbols.",
            examples=[["360ONE", "AARTIIND", "ABB", "ABBOTINDIA"]],
        ),
    ]


class FoEodRow(BaseModel):
    """
    One row per symbol/expiry per trading day — NSE F&O EoD bhavcopy.

    Maps to the UDiFF ``BhavCopy_NSE_FO_*`` CSV (and the legacy
    ``foMMMyyyybhav.csv.zip`` for dates before 2024-07-01).

    Futures rows have ``option_type = NULL`` and ``strike_price = 0``.
    Options rows have ``option_type = CE | PE`` and a valid ``strike_price``.
    """

    model_config = ConfigDict(from_attributes=True)

    symbol: Annotated[
        str,
        Field(
            description=(
                "Underlying trading symbol (e.g. RELIANCE, NIFTY, BANKNIFTY)."
            ),
            max_length=20,
            examples=["RELIANCE", "NIFTY", "BANKNIFTY"],
        ),
    ]
    trade_date: Annotated[
        date,
        Field(
            description="Date on which this data was recorded (trading session date).",
            examples=["2026-07-06"],
        ),
    ]
    expiry_date: Annotated[
        date,
        Field(
            description="Contract expiry date.",
            examples=["2026-07-30", "2026-08-27"],
        ),
    ]
    option_type: Annotated[
        OptionType | None,
        Field(
            default=None,
            description=(
                "Option contract classification.  ``None`` for futures rows, "
                "``CE`` (Call European) or ``PE`` (Put European) for options rows."
            ),
            examples=["CE", "PE"],
        ),
    ] = None
    strike_price: Annotated[
        Decimal,
        Field(
            description=(
                "Strike price of the option contract.  Set to ``0`` for futures rows."
            ),
            ge=0,
            examples=[24500.00, 0],
        ),
    ]
    instrument_type: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "NSE instrument type identifier (e.g. FUTSTK, OPTSTK, "
                "FUTIDX, OPTIDX).  ``None`` if not provided by the feed."
            ),
            max_length=8,
            examples=["FUTSTK", "OPTSTK", "OPTIDX"],
        ),
    ] = None
    open: Annotated[
        Decimal,
        Field(
            description="Opening price for this contract on the session.",
            ge=0,
            examples=[2520.50],
        ),
    ]
    high: Annotated[
        Decimal,
        Field(
            description="Highest price traded during the session.",
            ge=0,
            examples=[2545.00],
        ),
    ]
    low: Annotated[
        Decimal,
        Field(
            description="Lowest price traded during the session.",
            ge=0,
            examples=[2500.10],
        ),
    ]
    close: Annotated[
        Decimal | None,
        Field(
            default=None,
            description=(
                "Closing price of the contract.  May be ``None`` if no "
                "trade occurred or the contract was newly introduced."
            ),
            ge=0,
            examples=[2530.75],
        ),
    ] = None
    settle_price: Annotated[
        Decimal,
        Field(
            description="Settlement / final price for the session.",
            ge=0,
            examples=[2530.75],
        ),
    ]
    prev_close: Annotated[
        Decimal,
        Field(
            description="Previous trading session's closing price.",
            ge=0,
            examples=[2510.30],
        ),
    ]
    volume: Annotated[
        int,
        Field(
            description="Total number of contracts traded during the session.",
            ge=0,
            examples=[150000, 2500000],
        ),
    ]
    turnover: Annotated[
        Decimal,
        Field(
            description="Total turnover in lakhs (₹) for the session.",
            ge=0,
            examples=[37500000.00],
        ),
    ]
    open_interest: Annotated[
        int,
        Field(
            description="Number of open contracts at the end of the session.",
            ge=0,
            examples=[500000, 1200000],
        ),
    ]
    oi_change: Annotated[
        int,
        Field(
            description="Change in open interest from the previous session.",
            examples=[-25000, 45000],
        ),
    ]
    underlying_close: Annotated[
        Decimal | None,
        Field(
            default=None,
            description="Closing price of the underlying cash-market scrip/ index.",
            ge=0,
            examples=[2530.75, 18500.60],
        ),
    ] = None
    is_in_ban: Annotated[
        bool,
        Field(
            description=(
                "Whether the scrip is in the trade-for-trade / ban period "
                "under NSE's MWPL surveillance mechanism."
            ),
            examples=[False, True],
        ),
    ]


class ParticipantOiRow(BaseModel):
    """
    Aggregate F&O participant open-interest breakdown per trading day.

    Sourced from ``FO_PARTICIPANT_OI`` (``fao_participant_oi_*.csv``).
    One row per participant category per date — CLIENT, PRO, FII, DII.
    All OI values are in number of contracts (not rupees).
    """

    model_config = ConfigDict(from_attributes=True)

    trade_date: Annotated[
        date,
        Field(
            description="Trading date for this participant OI snapshot.",
            examples=["2026-07-06"],
        ),
    ]
    participant: Annotated[
        ParticipantType,
        Field(
            description=(
                "Participant category.  One of ``CLIENT`` (clients / retail), "
                "``PRO`` (proprietary traders), ``FII`` (foreign institutional "
                "investors), or ``DII`` (domestic institutional investors)."
            ),
            examples=["FII", "DII", "CLIENT", "PRO"],
        ),
    ]
    future_long: Annotated[
        int,
        Field(
            description="Number of long futures contracts held.",
            ge=0,
            examples=[450000, 1200000],
        ),
    ]
    future_short: Annotated[
        int,
        Field(
            description="Number of short futures contracts held.",
            ge=0,
            examples=[320000, 980000],
        ),
    ]
    option_call_long: Annotated[
        int,
        Field(
            description="Number of long call option contracts held.",
            ge=0,
            examples=[280000, 750000],
        ),
    ]
    option_call_short: Annotated[
        int,
        Field(
            description="Number of short (written) call option contracts held.",
            ge=0,
            examples=[310000, 890000],
        ),
    ]
    option_put_long: Annotated[
        int,
        Field(
            description="Number of long put option contracts held.",
            ge=0,
            examples=[220000, 650000],
        ),
    ]
    option_put_short: Annotated[
        int,
        Field(
            description="Number of short (written) put option contracts held.",
            ge=0,
            examples=[195000, 580000],
        ),
    ]
    total_long: Annotated[
        int,
        Field(
            description="Total long open interest (futures + calls + puts).",
            ge=0,
            examples=[950000, 2600000],
        ),
    ]
    total_short: Annotated[
        int,
        Field(
            description="Total short open interest (futures + calls + puts).",
            ge=0,
            examples=[825000, 2450000],
        ),
    ]
