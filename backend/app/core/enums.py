from enum import StrEnum


class FileKey(StrEnum):
    """
    Every NSE EoD file that vriddhi knows how to download.

    Each member maps 1-to-1 with a key returned by ``build_urls()``.
    Groupings follow NSE's own segment structure (CM, FO, Index, Other).

    ``FO_COMBINED_OI`` is intentionally present — it is a SKIP sentinel
    in ``build_urls()`` because ``FO_MWPL`` already downloads the same
    ZIP. Having it as a named key (rather than a bare string) means the
    pipeline can log it properly and tests can assert on it explicitly.

    ``FII_DII_NSE``, ``FII_DII_COMBINED``, and ``CORPORATE_ACTIONS`` have
    ``None`` URLs in ``build_urls()`` — they require a manual browser
    session. The enum exists so the audit table and status endpoint can
    surface them as ``MANUAL_REQUIRED`` rather than silently omitting them.
    """

    # ── Cash Market ──────────────────────────────────────────────────────
    CM_BHAVCOPY_UDIFF = "cm_bhavcopy_udiff"
    CM_MARKET_ACTIVITY = "cm_market_activity"
    CM_BULK_DEALS = "cm_bulk_deals"
    CM_BLOCK_DEALS = "cm_block_deals"
    CM_SHORT_SELLING = "cm_short_selling"
    CM_52W_HIGH_LOW = "cm_52w_high_low"

    # ── Futures & Options ─────────────────────────────────────────────────
    FO_BHAVCOPY_UDIFF = "fo_bhavcopy_udiff"
    FO_SPAN = "fo_span"
    FO_COMBINED_OI = "fo_combined_oi"  # SKIP — downloaded as part of FO_MWPL
    FO_PARTICIPANT_OI = "fo_participant_oi"
    FO_PARTICIPANT_VOL = "fo_participant_vol"
    FO_MARKET_ACTIVITY = "fo_market_activity"
    FO_SECBAN_TODAY = "fo_secban_today"
    FO_SECBAN_DATED = "fo_secban_dated"
    FO_MWPL = "fo_mwpl"

    # ── Index ─────────────────────────────────────────────────────────────
    INDEX_SNAPSHOT = "index_snapshot"

    # ── Other / manual ────────────────────────────────────────────────────
    FII_DII_NSE = "fii_dii_nse"  # None URL — manual download
    FII_DII_COMBINED = "fii_dii_combined"  # None URL — manual download
    ETF_EOD = "etf_eod"
    CORPORATE_ACTIONS = "corporate_actions"  # None URL — manual download

    @classmethod
    def cash_market(cls) -> frozenset[FileKey]:
        return frozenset(
            {
                cls.CM_BHAVCOPY_UDIFF,
                cls.CM_MARKET_ACTIVITY,
                cls.CM_BULK_DEALS,
                cls.CM_BLOCK_DEALS,
                cls.CM_SHORT_SELLING,
                cls.CM_52W_HIGH_LOW,
            }
        )

    @classmethod
    def futures_and_options(cls) -> frozenset[FileKey]:
        return frozenset(
            {
                cls.FO_BHAVCOPY_UDIFF,
                cls.FO_SPAN,
                cls.FO_COMBINED_OI,
                cls.FO_PARTICIPANT_OI,
                cls.FO_PARTICIPANT_VOL,
                cls.FO_MARKET_ACTIVITY,
                cls.FO_SECBAN_TODAY,
                cls.FO_SECBAN_DATED,
                cls.FO_MWPL,
            }
        )

    @classmethod
    def index_snapshot(cls) -> frozenset[FileKey]:
        return frozenset({cls.INDEX_SNAPSHOT})

    @classmethod
    def manual_only(cls) -> frozenset[FileKey]:
        """
        Keys whose URLs are None - require a browser session to obtain.
        """
        return frozenset({cls.FII_DII_NSE, cls.FII_DII_COMBINED, cls.CORPORATE_ACTIONS})

    @classmethod
    def skip_sentinel(cls) -> frozenset[FileKey]:
        """
        Keys whose build_urls() value is the string "SKIP".
        The downloader records these as SKIPPED in the audit log without
        attempting an HTTP request.
        """
        return frozenset({cls.FO_COMBINED_OI})

    @classmethod
    def zip_files(cls) -> frozenset[FileKey]:
        """Keys whose remote file is a ZIP archive requiring extraction."""
        return frozenset(
            {
                cls.CM_BHAVCOPY_UDIFF,
                cls.FO_BHAVCOPY_UDIFF,
                cls.FO_SPAN,
                cls.FO_MARKET_ACTIVITY,
                cls.FO_MWPL,
            }
        )

    @classmethod
    def undated_static(cls) -> frozenset[FileKey]:
        """
        Keys whose NSE URL contains no date component — the server always
        serves the current day's file under a fixed filename.
        The writer stamps these with the trade date on save using
        ``DATED_FILENAME_MAP``.
        """
        return frozenset(
            {
                cls.CM_BULK_DEALS,
                cls.CM_BLOCK_DEALS,
                cls.FO_SECBAN_TODAY,
                cls.FII_DII_NSE,
                cls.FII_DII_COMBINED,
                cls.ETF_EOD,
                cls.CORPORATE_ACTIONS,
            }
        )


class DownloadStatus(StrEnum):
    """
    Terminal status of a single file download attempt.

    Stored in the ``download_audit.status`` column.
    The pipeline checks these to decide whether to attempt parsing.

    ``SKIPPED`` — the key had a "SKIP" sentinel in build_urls(), meaning
    another key already covers this file. Not an error.

    ``MANUAL_REQUIRED`` — the key has a None URL. No download was attempted.
    The user must place the file in the date directory manually.

    ``ALREADY_EXISTS`` — file was present on disk from a previous run.
    The downloader does not re-download existing files.
    """

    SUCCESS = "success"
    FAILED = "failed"  # exhausted all retries
    NOT_FOUND = "not_found"  # HTTP 404
    FORBIDDEN = "forbidden"  # HTTP 403 persisted after cookie refresh
    TIMEOUT = "timeout"  # httpx.TimeoutException exhausted retries
    BAD_ZIP = "bad_zip"  # download succeeded but ZIP extraction failed
    INVALID_FILE = "invalid_file"  # file too small or not valid CSV/JSON/ZIP
    SKIPPED = "skipped"  # SKIP sentinel — intentional no-op
    MANUAL_REQUIRED = "manual_required"  # None URL — browser session required
    ALREADY_EXISTS = "already_exists"  # file on disk, skipped re-download


class ParseStatus(StrEnum):
    """
    Terminal status of a single file parse attempt.
    Stored in ``download_audit.parse_status``.
    """

    SUCCESS = "success"
    FAILED = "failed"  # unhandled exception in the parser
    EMPTY = "empty"  # parsed DataFrame had zero rows
    SCHEMA_MISMATCH = "schema_mismatch"  # columns don't match expected layout
    SKIPPED = "skipped"  # no parser registered for this FileKey
    NOT_ATTEMPTED = "not_attempted"  # download did not succeed; parse not run


class LoadStatus(StrEnum):
    """
    Terminal status of a database load attempt.
    Stored in ``download_audit.load_status``.
    """

    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"  # no loader registered for this FileKey
    NOT_ATTEMPTED = "not_attempted"  # parse did not succeed; load not run


class IngestStatus(StrEnum):
    """Pipeline status for a single file — stored in ``ingestion_log.status``.

    Terminal statuses: ``SUCCESS``, ``FAILED``, ``PARTIAL``, ``SKIPPED``,
    ``MANUAL``.  Non-terminal: ``DOWNLOADING``, ``PARSING``, ``LOADING``.

    The API route checks for non-terminal rows to return 409 on duplicate
    pipeline trigger.
    """

    DOWNLOADING = "DOWNLOADING"
    PARSING = "PARSING"
    LOADING = "LOADING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    PARTIAL = "PARTIAL"
    SKIPPED = "SKIPPED"
    MANUAL = "MANUAL"
    CANCELLED = "CANCELLED"


class JobStatus(StrEnum):
    """Lifecycle status of a pipeline job."""

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    CANCELLED = "CANCELLED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ParticipantType(StrEnum):
    """F&O participant category for OI / volume breakdown."""

    CLIENT = "CLIENT"
    PRO = "PRO"
    FII = "FII"
    DII = "DII"


class OptionType(StrEnum):
    """Option contract classification — Call or Put."""

    CE = "CE"
    PE = "PE"


class HolidaySource(StrEnum):
    """
    Where did this holiday record come from?
    Lets you audit and selectively override entries without
    deleting them — important when NSE quietly revises a circular.
    """

    PANDAS_MARKET_CAL = "pandas_market_cal"  # seeded from pandas_market_calendars
    NSE_API = "nse_api"  # from holiday-master API (current year)
    NSE_CIRCULAR = "nse_circular"  # manually entered from a PDF circular
    MANUAL_OVERRIDE = "manual_override"  # human correction


class MarketSegment(StrEnum):
    """
    NSE market segment identifiers.

    Used in ``TradingDay`` (per-segment close flags) and in the
    ``download_audit`` table to associate a file key with its segment.
    Also used by the pipeline to decide which keys to attempt when a
    segment is closed (e.g. CM closed but FO open on a state holiday).
    """

    CM = "cm"  # Cash Market / Equities
    FO = "fo"  # Futures & Options
    CD = "cd"  # Currency Derivatives
    COM = "com"  # Commodities (MCX — out of scope for now, here for completeness)
