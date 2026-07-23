from abc import ABC
from collections.abc import Sequence
from datetime import date
from typing import ClassVar

import asyncpg

from app.core.enums import FileKey, IngestStatus
from app.db.bulk import copy_dataframe
from app.ingestion.parsers.models import ParseResult


class BaseLoader(ABC):
    """Load a ``ParseResult`` into the database and update the audit trail.

    Each subclass handles exactly one table.  The caller is responsible
    for managing the database transaction — ``load()`` runs inside the
    caller's transaction and does **not** commit or roll back.

    Subclasses **must** set the following class variables:

    * ``table_name`` — target SQL table (no schema prefix)
    * ``conflict_columns`` — columns that identify a unique row (or
      ``None`` for append-only tables)
    * ``file_key`` — the ``FileKey`` this loader corresponds to
    """

    table_name: ClassVar[str]
    conflict_columns: ClassVar[Sequence[str] | None]
    file_key: ClassVar[FileKey]

    async def load(
        self,
        conn: asyncpg.Connection,
        result: ParseResult,
        *,
        load_seconds: float | None = None,
        job_id: str | None = None,
    ) -> int:
        """
        Insert parsed data into the target table and write a SUCCESS row
        to ``ingestion_log``.

        Parameters
        ----------
        conn:
            Active asyncpg connection (caller's transaction).
        result:
            Parsed data with typed DataFrame.
        load_seconds:
            Elapsed time for the COPY operation (optional).
        job_id:
            UUID string of the parent ``PipelineJob`` (optional).

        Returns
        -------
        int
            Number of rows inserted into the target table.

        Raises
        ------
        Exception
            Any exception from ``copy_dataframe`` propagates unmodified.
            The caller is responsible for writing a FAILED audit row.
        """
        rows = await copy_dataframe(
            conn=conn,
            table=self.table_name,
            df=result.df,
            columns=list(result.df.columns),
            conflict_columns=self.conflict_columns,
        )

        await self._upsert_audit(
            conn=conn,
            trade_date=result.trade_date,
            rows_inserted=rows,
            skipped_rows=result.skipped_rows,
            rejected_rows=result.rejected_rows,
            rows_downloaded=result.total_rows,
            load_seconds=load_seconds,
            parse_seconds=result.parse_seconds,
            job_id=job_id,
        )

        return rows

    async def _upsert_audit(
        self,
        conn: asyncpg.Connection,
        trade_date: date,
        rows_inserted: int,
        skipped_rows: int,
        rejected_rows: int,
        rows_downloaded: int,
        load_seconds: float | None,
        parse_seconds: float | None,
        job_id: str | None = None,
    ) -> None:
        """Upsert an ``ingestion_log`` row for this (date, file_key)."""
        tag = await conn.execute(
            "UPDATE ingestion_log "
            "SET status = $1, rows_inserted = $2, rows_skipped = $3, "
            "    rows_rejected = $4, load_seconds = $5, "
            "    rows_downloaded = $6, parse_seconds = $7 "
            "WHERE trade_date = $8 AND file_key = $9",
            IngestStatus.SUCCESS.value,
            rows_inserted,
            skipped_rows,
            rejected_rows,
            load_seconds,
            rows_downloaded,
            parse_seconds,
            trade_date,
            self.file_key.value,
        )

        if int(tag.split()[-1]) == 0:
            await conn.execute(
                "INSERT INTO ingestion_log "
                "(trade_date, file_key, status, rows_inserted, rows_skipped, "
                " rows_rejected, load_seconds, rows_downloaded, parse_seconds, job_id) "
                "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)",
                trade_date,
                self.file_key.value,
                IngestStatus.SUCCESS.value,
                rows_inserted,
                skipped_rows,
                rejected_rows,
                load_seconds,
                rows_downloaded,
                parse_seconds,
                job_id,
            )
