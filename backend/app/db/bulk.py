from collections.abc import Sequence
from typing import cast
from uuid import uuid4

import asyncpg
import pandas as pd


# BUG: If records contain None for a NOT NULL column, COPY raises
#       NotNullViolationError which aborts the caller's transaction.
#       Subsequent SQLAlchemy ops fail with InFailedSQLTransactionError
#       and the per-file except handler in pipeline.py can't write FAILED
#       audit rows — only "unhandled pipeline error" is set by outer catch.
#       See FoBhavcopyParser (strike_price for futures) for a real instance.
async def copy_dataframe(
    *,
    conn: asyncpg.Connection,
    table: str,
    df: pd.DataFrame,
    columns: Sequence[str],
    conflict_columns: Sequence[str] | None = None,
) -> int:
    """
    Bulk-insert a DataFrame into ``table`` using asyncpg's binary COPY protocol.

    If ``conflict_columns`` is provided the function is **idempotent**: it
    creates a temporary table (``ON COMMIT DROP``), COPYs into it, DELETEs any
    rows in the target that match on ``(conflict_columns)``, then INSERTs from
    the temp table.  Re-running with the same data silently replaces the old
    rows instead of duplicating them.

    If ``conflict_columns`` is ``None`` the function appends directly with no
    conflict resolution.  The caller is responsible for ensuring the operation
    is safe to re-run (e.g. by truncating first or using a unique constraint).

    The entire operation runs in the caller's transaction — commit / rollback
    is the caller's responsibility.  The temp table auto-drops on commit, so
    there is no persistent garbage after a successful run.

    Parameters
    ----------
    conn:
        An active asyncpg connection (transaction-safe).
    table:
        Target table name (must exist, no schema prefix).
    df:
        DataFrame whose columns have already been coerced to the correct types.
    columns:
        Column names to COPY (order must match ``df``).
    conflict_columns:
        Subset of ``columns`` that identifies a unique row.  Rows in the target
        table matching on these columns are deleted before the insert.

    Returns
    -------
    int
        Number of rows inserted into the target table.
    """
    cols_sql = ", ".join(columns)

    records = [
        tuple(None if isinstance(v, float) and pd.isna(v) else v for v in row)
        for row in df[columns].itertuples(index=False, name=None)
    ]

    if conflict_columns:
        temp_table = f"_tmp_{table}_{uuid4().hex}"

        await conn.execute(
            f"CREATE TEMPORARY TABLE {temp_table} ("
            f"  LIKE {table} INCLUDING DEFAULTS"
            f") ON COMMIT DROP"
        )

        await conn.copy_records_to_table(
            table_name=temp_table,
            records=records,
            columns=columns,
        )

        join_cond = " AND ".join(f"t.{c} = s.{c}" for c in conflict_columns)

        await conn.execute(
            f"DELETE FROM {table} t USING {temp_table} s WHERE {join_cond}"
        )

        result = await conn.execute(
            f"INSERT INTO {table} ({cols_sql}) SELECT {cols_sql} FROM {temp_table}"
        )
    else:
        result = cast(
            str,
            await conn.copy_records_to_table(
                table_name=table,
                records=records,
                columns=columns,
            ),
        )

    return int(result.split()[-1])
