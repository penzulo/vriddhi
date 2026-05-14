import logging
from datetime import date

import pandas as pd
import pandas_market_calendars as mcal
import psycopg
import uvloop
from psycopg import sql

from app.core.config import settings
from app.core.enums import HolidaySource
from app.db.models import TradingDay

logger = logging.getLogger(__name__)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

NSE = mcal.get_calendar("NSE")

SEED_FROM = date(2005, 1, 1)
SEED_TO = date(2027, 12, 31)


def generate_trading_days() -> list[tuple]:
    logger.info(
        "Generating trading calendar from %s -> %s",
        SEED_FROM,
        SEED_TO,
    )

    schedule = NSE.schedule(
        start_date=SEED_FROM.isoformat(),
        end_date=SEED_TO.isoformat(),
    )

    trading_dates: set[date] = set(schedule.index.date)

    all_dates = pd.date_range(
        start=SEED_FROM,
        end=SEED_TO,
        freq="D",
    )

    rows: list[tuple] = []

    for ts in all_dates:
        d = ts.date()

        is_trading_day = d in trading_dates

        holiday_name: str | None = None

        if not is_trading_day:
            if d.weekday() >= 5:
                holiday_name = "Weekend"
            else:
                holiday_name = "Market Holiday"

        rows.append(
            (
                d,
                is_trading_day,
                holiday_name,
                not is_trading_day,
                not is_trading_day,
                not is_trading_day,
                False,
                HolidaySource.PANDAS_MARKET_CAL.value,
                d.year,
            )
        )

    logger.info("Generated %s rows", len(rows))

    return rows


COPY_SQL = """
COPY trading_days (
    trade_date,
    is_trading_day,
    holiday_name,
    cm_closed,
    fo_closed,
    cd_closed,
    is_muhurat,
    source,
    year
)
FROM STDIN
"""


async def seed(dsn: str) -> None:
    rows = generate_trading_days()
    logger.info("Connecting to PostgreSQL")

    async with await psycopg.AsyncConnection.connect(dsn) as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                sql.SQL("TRUNCATE TABLE {}").format(
                    sql.Identifier(TradingDay.__tablename__)
                )
            )
            logger.info("Starting COPY")

            async with cur.copy(COPY_SQL) as copy:
                for row in rows:
                    await copy.write_row(row)

            logger.info("COPY complete")

        await conn.commit()

    logger.info("Seed complete")


if __name__ == "__main__":
    uvloop.run(
        seed(
            settings.DATABASE_URL_SYNC.unicode_string(),
        )
    )
