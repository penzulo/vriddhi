from collections.abc import Sequence
from typing import cast

import asyncpg
import pandas as pd


async def copy_dataframe(
    *, conn: asyncpg.Connection, table: str, df: pd.DataFrame, columns: Sequence[str]
) -> int:
    """
    Bulk-insert a DataFrame into `table` using asyncpg's binary COPY protocol.
    Returns the number of rows inserted.

    Caller is responsible for:
    - ensuring column order in `columns` matches the DataFrame
    - type coercion before calling (asyncpg is strict about Python types)
    - ON CONFLICT handling — use a temp table + INSERT SELECT if needed
    """
    records = list(df[list(columns)].itertuples(index=False, name=None))
    result = cast(
        str,
        await conn.copy_records_to_table(
            table_name=table, records=records, columns=columns
        ),
    )

    return int(result.split()[-1])
