# Architecture Decision Record (ADR): Bulk Data Ingestion Strategy

## Status
**Accepted**

## Context
The data ingestion pipeline must efficiently process and insert large volumes of historical stock market data. The data is transformed and held in memory as Pandas DataFrames. We need to write these DataFrames to a PostgreSQL database as fast as possible. 

We evaluated using SQLAlchemy's ORM (`AsyncSession.add_all`) versus dropping down to the raw database driver to use `asyncpg`'s native `copy_records_to_table` method.

## Decision
We will bypass the SQLAlchemy ORM for bulk data ingestion and use **`asyncpg.Connection.copy_records_to_table`** to load Pandas DataFrames into PostgreSQL via the binary `COPY` protocol.

## Rationale

1. **Elimination of ORM Serialization Overhead:**
   Using SQLAlchemy's ORM (`AsyncSession.add_all`) requires instantiating a Python class instance for every single row being inserted. For datasets with tens of thousands of rows, this data serialization step is computationally expensive, memory-intensive, and entirely unnecessary for a write-only pipeline.

2. **The Speed of the `COPY` Protocol:**
   Standard `INSERT` statements force PostgreSQL to parse the SQL string, plan the query, and execute it row-by-row (or batch-by-batch). The `COPY` protocol streams raw binary data directly into the table, bypassing the query planner entirely. This is the fastest possible way to write data to Postgres.

3. **Favorable CPU vs. I/O Trade-off:**
   While converting a Pandas DataFrame into a list of tuples is a synchronous, CPU-bound operation in Python, the time "lost" in this memory transformation is heavily outweighed by the massive reduction in database I/O and network latency achieved by using `COPY`.

4. **Strict Type Coercion:**
   `asyncpg` enforces strict Python-to-PostgreSQL type matching. By bypassing the ORM's type abstraction, we are forced to ensure our Pandas transformations (type coercion, handling `NaN`/`None`) are perfectly aligned with our database schema before execution, resulting in higher data integrity.

## Standard Implementation
To standardize this ingestion method, we will use the following utility function across the pipeline:

```python
import asyncpg
import pandas as pd
from typing import Sequence, cast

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
