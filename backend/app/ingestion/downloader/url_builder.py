from datetime import date
from typing import Final

from app.core.enums import FileKey

BASE_ARCHIVE: Final[str] = "https://nsearchives.nseindia.com"
BASE_ARCHIVE2: Final[str] = "https://archives.nseindia.com"
BASE_MAIN: Final[str] = "https://www.nseindia.com"

UDIFF_CUTOVER: Final[date] = date(2024, 7, 1)
ETF_REFERER: Final[str] = f"{BASE_MAIN}/market-data/exchange-traded-funds-etf"
COOKIE_SEED_URLS: Final = (
    f"{BASE_MAIN}/api/holiday-master?type=trading",
    BASE_MAIN,
    f"{BASE_MAIN}/all-reports",
)


class NSEUrlBuilder:
    """
    Builds NSE EoD URLs and local filenames for a given trading date.
    All methods are static so instantiation is never needed.
    """

    @staticmethod
    def build_urls(*, trade_date: date) -> dict[FileKey, str | None]:
        """
        Returns ``{FileKey: url | None | "SKIP"}`` for all NSE EoD files.

        ``None``   -> manual download required (browser session needed).
        ``"SKIP"`` -> intentional no-op; another key covers this file.

        Automatically selects UDiFF vs legacy bhavcopy URLs based on
        ``UDIFF_CUTOVER``. Caller must ensure ``trade_date`` is a valid
        trading day — this function does not validate dates.
        """

        d = trade_date
        Y = NSEUrlBuilder._Y(d=d)
        D = NSEUrlBuilder._D(d=d)
        dm = NSEUrlBuilder._dm(d=d)
        DMY = NSEUrlBuilder._DMY(d=d)

        if d >= UDIFF_CUTOVER:
            cm_bhav = (
                f"{BASE_ARCHIVE}/content/cm/BhavCopy_NSE_CM_0_0_0_{Y}_F_0000.csv.zip"
            )
            fo_bhav = (
                f"{BASE_ARCHIVE}/content/fo/BhavCopy_NSE_FO_0_0_0_{Y}_F_0000.csv.zip"
            )
        else:
            cm_bhav = NSEUrlBuilder._legacy_cm_bhavcopy(d=d)
            fo_bhav = NSEUrlBuilder._legacy_fo_bhavcopy(d=d)

        return {
            FileKey.CM_BHAVCOPY_UDIFF: cm_bhav,
            FileKey.CM_MARKET_ACTIVITY: f"{BASE_ARCHIVE}/archives/equities/mto/MTO_{D}.DAT",
            FileKey.CM_BULK_DEALS: f"{BASE_ARCHIVE}/content/equities/bulk.csv",
            FileKey.CM_BLOCK_DEALS: f"{BASE_ARCHIVE}/content/equities/block.csv",
            FileKey.CM_SHORT_SELLING: f"{BASE_ARCHIVE}/archives/equities/shortSelling/shortselling_{dm}.csv",
            FileKey.CM_52W_HIGH_LOW: f"{BASE_ARCHIVE}/content/CM_52_wk_High_low_{dm}.csv",
            # Futures & Options
            FileKey.FO_BHAVCOPY_UDIFF: fo_bhav,
            FileKey.FO_SPAN: f"{BASE_ARCHIVE}/archives/nsccl/span/nsccl.{Y}.s.zip",
            FileKey.FO_COMBINED_OI: "SKIP",  # contained inside FO_MWPL zip
            FileKey.FO_PARTICIPANT_OI: f"{BASE_ARCHIVE2}/content/nsccl/fao_participant_oi_{dm}.csv",
            FileKey.FO_PARTICIPANT_VOL: f"{BASE_ARCHIVE2}/content/nsccl/fao_participant_vol_{dm}.csv",
            FileKey.FO_MARKET_ACTIVITY: f"{BASE_ARCHIVE}/archives/fo/mkt/fo{D}.zip",
            FileKey.FO_SECBAN_TODAY: f"{BASE_ARCHIVE}/content/fo/fo_secban.csv",
            FileKey.FO_SECBAN_DATED: f"{BASE_ARCHIVE}/archives/fo/sec_ban/fo_secban_{dm}.csv",
            FileKey.FO_MWPL: f"{BASE_ARCHIVE}/archives/nsccl/mwpl/combineoi_{dm}.zip",
            # Index
            FileKey.INDEX_SNAPSHOT: f"{BASE_ARCHIVE}/content/indices/ind_close_all_{dm}.csv",
            # Other
            FileKey.FII_DII_NSE: None,  # browser session required
            FileKey.FII_DII_COMBINED: None,  # browser session required
            FileKey.ETF_EOD: f"{BASE_MAIN}/api/etf?index=MW-ETF-{DMY}.csv",
            FileKey.CORPORATE_ACTIONS: None,  # dynamic AJAX tokens required
        }

    @staticmethod
    def build_dated_filename(*, key: FileKey, trade_date: date) -> str | None:
        """
        Returns the local filename for keys whose NSE URL has no date component.
        Returns ``None`` for all other keys — the writer uses the URL's last path segment.
        """

        dm = NSEUrlBuilder._dm(d=trade_date)
        dmy = NSEUrlBuilder._DMY(d=trade_date)

        overrides: dict[FileKey, str] = {
            FileKey.CM_BULK_DEALS: f"bulk_{dm}.csv",
            FileKey.CM_BLOCK_DEALS: f"block_{dm}.csv",
            FileKey.FO_SECBAN_TODAY: f"fo_secban_today_{dm}.csv",
            FileKey.FII_DII_NSE: f"fii_dii_nse_{dm}.csv",
            FileKey.FII_DII_COMBINED: f"fii_dii_combined_{dm}.csv",
            FileKey.ETF_EOD: f"MW-ETF-{dmy}.json",
            FileKey.CORPORATE_ACTIONS: f"CF-CA-equities-{dmy}.csv",
        }

        return overrides.get(key)

    @staticmethod
    def _Y(*, d: date) -> str:
        """
        YYYYMMDD — UDiFF bhavcopies.
        """
        return d.strftime("%Y%m%d")

    @staticmethod
    def _D(*, d: date) -> str:
        """
        DDMMYYYY — market activity, secban, mwpl.
        """
        return d.strftime("%d%m%Y")

    @staticmethod
    def _dm(*, d: date) -> str:
        """
        DDMMYYYY — short selling, 52w, participant files.
        """
        return d.strftime("%d%m%Y")

    @staticmethod
    def _DMY(*, d: date) -> str:
        """
        DD-Mon-YYYY — ETF API query param, corporate actions.
        """
        return d.strftime("%d-%b-%Y")

    # ------------------------------------------------------------------
    # Legacy URL builders (pre UDIFF_CUTOVER)
    # ------------------------------------------------------------------

    @staticmethod
    def _legacy_cm_bhavcopy(*, d: date) -> str:
        y, m, dd = d.strftime("%Y"), d.strftime("%b").upper(), d.strftime("%d")
        return f"{BASE_ARCHIVE}/content/historical/EQUITIES/{y}/{m}/cm{dd}{m}{y}bhav.csv.zip"

    @staticmethod
    def _legacy_fo_bhavcopy(*, d: date) -> str:
        y, m, dd = d.strftime("%Y"), d.strftime("%b").upper(), d.strftime("%d")
        return f"{BASE_ARCHIVE}/content/historical/fo/{y}/{m}/fo{dd}{m}{y}bhav.csv.zip"
