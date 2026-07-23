import uuid
from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import IngestStatus, JobStatus


class PipelineTriggerRequest(BaseModel):
    """
    Request body to trigger the ingestion pipeline for a single trading date.

    Validated by the route: the date must be a known trading day and no
    non-terminal pipeline run (DOWNLOADING / PARSING / LOADING) must already
    exist for this date, otherwise a 400 or 409 is returned.
    """

    trade_date: Annotated[
        date,
        Field(
            description=(
                "Target trading date for the pipeline run.  Must be a listed "
                "trading day in the calendar and must not already have a "
                "pipeline in progress."
            ),
            examples=["2026-07-06"],
        ),
    ]


class PipelineTriggerResponse(BaseModel):
    """
    Response returned when a pipeline trigger request is accepted (HTTP 202).

    The job is enqueued in Redis via arq.  Poll ``status_url`` or subscribe
    to the WebSocket endpoint for real-time progress.
    """

    job_id: Annotated[
        uuid.UUID,
        Field(
            description="Unique job identifier.  Use this for cancel/pause/resume "
            "via WebSocket or HTTP endpoints.",
            examples=["uuid-here"],
        ),
    ]
    trade_date: Annotated[
        date,
        Field(
            description="The trading date that was triggered.",
            examples=["2026-07-06"],
        ),
    ]
    status: Annotated[
        JobStatus,
        Field(
            description="Initial job status.",
            examples=["PENDING"],
        ),
    ] = JobStatus.PENDING
    status_url: Annotated[
        str,
        Field(
            description=(
                "Relative URL to poll for pipeline status.  Returns a "
                "paginated list of per-file status rows for the triggered date."
            ),
            examples=["/api/v1/pipeline/status?trade_date=2026-07-06"],
        ),
    ]
    message: Annotated[
        str,
        Field(
            description="Human-readable confirmation message.",
            examples=["Pipeline triggered"],
        ),
    ]


class PipelineTriggerRangeRequest(BaseModel):
    from_date: Annotated[
        date,
        Field(
            description="Start date (inclusive, YYYY-MM-DD). Must be a trading day.",
            examples=["2026-07-01"],
        ),
    ]
    to_date: Annotated[
        date,
        Field(
            description="End date (inclusive, YYYY-MM-DD). Must be a trading day.",
            examples=["2026-07-06"],
        ),
    ]
    concurrency: Annotated[
        int,
        Field(
            default=8,
            ge=1,
            le=32,
            description="Max concurrent downloads/parses/loads (default: 8).",
        ),
    ] = 8


class PipelineTriggerRangeResponse(BaseModel):
    from_date: Annotated[
        date,
        Field(
            description="Start date that was triggered.",
            examples=["2026-07-01"],
        ),
    ]
    to_date: Annotated[
        date,
        Field(
            description="End date that was triggered.",
            examples=["2026-07-06"],
        ),
    ]
    total_dates: Annotated[
        int,
        Field(
            description="Number of unprocessed dates found in the range.",
            examples=[4],
        ),
    ]
    job_ids: Annotated[
        list[uuid.UUID],
        Field(
            description="IDs of all jobs enqueued for this range.",
        ),
    ]
    message: Annotated[
        str,
        Field(
            description="Human-readable confirmation message.",
            examples=["Pipeline triggered for 4 dates"],
        ),
    ]


class PipelineStatusRow(BaseModel):
    """
    Per-file status row from the ingestion log.

    One row per ``(trade_date, file_key)`` combination.  The ``status``
    field reflects the latest stage reached (DOWNLOADING → PARSING →
    LOADING → SUCCESS / FAILED / SKIPPED / PARTIAL / MANUAL).

    When ``job_id`` is non-null the row belongs to a tracked pipeline job
    and can be cancelled / paused / resumed via the job endpoints or WS.
    """

    model_config = ConfigDict(from_attributes=True)

    job_id: Annotated[
        uuid.UUID | None,
        Field(
            default=None,
            description=(
                "Pipeline job identifier that owns this file entry.  "
                "``null`` for backfill runs that bypass the job system."
            ),
        ),
    ] = None
    trade_date: Annotated[
        date,
        Field(
            description="Trading date for this log entry.",
            examples=["2026-07-06"],
        ),
    ]
    file_key: Annotated[
        str,
        Field(
            description=(
                "File key identifying the NSE report type "
                "(e.g. ``cm_bhavcopy_udiff``, ``fo_participant_oi``)."
            ),
            max_length=60,
            examples=["cm_bhavcopy_udiff", "fo_participant_oi", "index_snapshot"],
        ),
    ]
    status: Annotated[
        IngestStatus,
        Field(
            description=(
                "Current pipeline stage or terminal status for this file. "
                "Non-terminal: ``DOWNLOADING``, ``PARSING``, ``LOADING``. "
                "Terminal: ``SUCCESS``, ``FAILED``, ``PARTIAL``, "
                "``SKIPPED``, ``MANUAL``."
            ),
            examples=["SUCCESS", "FAILED", "SKIPPED"],
        ),
    ]
    rows_inserted: Annotated[
        int,
        Field(
            description="Number of rows successfully inserted into the target table.",
            ge=0,
            examples=[1800, 0],
        ),
    ]
    rows_downloaded: Annotated[
        int,
        Field(
            description="Number of rows parsed from the downloaded file.",
            ge=0,
            examples=[1850, 0],
        ),
    ]
    rows_skipped: Annotated[
        int,
        Field(
            description="Number of rows skipped (e.g. filtered out during parse).",
            ge=0,
            examples=[50, 0],
        ),
    ]
    rows_rejected: Annotated[
        int,
        Field(
            description=(
                "Number of rows rejected due to schema or validation errors "
                "during load."
            ),
            ge=0,
            examples=[3, 0],
        ),
    ]
    error_message: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "Error message if the pipeline stage failed.  ``None`` when "
                "``status`` is ``SUCCESS``, ``SKIPPED``, or ``MANUAL``."
            ),
            examples=[
                "HTTP 404: file not found",
                "ParserError: unexpected column layout",
            ],
        ),
    ] = None
    created_at: Annotated[
        datetime,
        Field(
            description="Timestamp when this ingestion log entry was created.",
            examples=["2026-07-06T15:30:00Z"],
        ),
    ]


class PipelineJobRow(BaseModel):
    """Summary of a single pipeline job."""

    model_config = ConfigDict(from_attributes=True)

    id: Annotated[
        uuid.UUID,
        Field(description="Unique job identifier."),
    ]
    trade_date: Annotated[
        date,
        Field(description="Trading date being processed."),
    ]
    status: Annotated[
        JobStatus,
        Field(description="Current job lifecycle status."),
    ]
    file_keys_done: Annotated[
        int,
        Field(description="Number of file keys processed so far.", ge=0),
    ]
    file_keys_total: Annotated[
        int,
        Field(description="Total number of file keys to process.", ge=0),
    ]
    error_message: Annotated[
        str | None,
        Field(description="Error message if the job failed.", default=None),
    ] = None
    created_at: Annotated[
        datetime | None,
        Field(description="Timestamp when the job was created."),
    ] = None
    started_at: Annotated[
        datetime | None,
        Field(description="Timestamp when the job started running."),
    ] = None
    finished_at: Annotated[
        datetime | None,
        Field(description="Timestamp when the job reached a terminal status."),
    ] = None
