from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import IngestStatus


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

    The actual work runs as a FastAPI ``BackgroundTask``.  Poll the
    ``status_url`` to observe completion or failure.
    """

    trade_date: Annotated[
        date,
        Field(
            description="The trading date that was triggered.",
            examples=["2026-07-06"],
        ),
    ]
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
    """

    model_config = ConfigDict(from_attributes=True)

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
