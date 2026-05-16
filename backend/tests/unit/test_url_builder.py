from datetime import date

import pytest

from app.core.enums import FileKey
from app.ingestion.downloader.url_builder import (
    BASE_ARCHIVE,
    BASE_ARCHIVE2,
    BASE_MAIN,
    NSEUrlBuilder,
)


class TestBuildUrlsContract:
    """
    build_urls() must always return a complete, well-typed mapping.
    """

    def test_returns_every_file_key(self, udiff_date: date) -> None:
        urls = NSEUrlBuilder.build_urls(trade_date=udiff_date)
        assert set(urls.keys()) == set(FileKey), (
            f"Missing keys: {set(FileKey) - set(urls.keys())}"
        )

    def test_all_values_are_str_or_none(self, udiff_date: date) -> None:
        urls = NSEUrlBuilder.build_urls(trade_date=udiff_date)
        for key, value in urls.items():
            assert value is None or isinstance(value, str), (
                f"{key}: expected str | None, got {type(value)!r}"
            )

    def test_manual_keys_are_none(self, udiff_date: date) -> None:
        urls = NSEUrlBuilder.build_urls(trade_date=udiff_date)
        for key in FileKey.manual_only():
            assert urls[key] is None, (
                f"{key}: expected None (manual download), got {urls[key]!r}"
            )

    def test_skip_keys_are_skip_sentinel(self, udiff_date: date) -> None:
        urls = NSEUrlBuilder.build_urls(trade_date=udiff_date)
        for key in FileKey.skip_sentinel():
            assert urls[key] == "SKIP", (
                f"{key}: expected 'SKIP' sentinel, got {urls[key]!r}"
            )

    def test_all_non_sentinel_urls_start_with_https(self, udiff_date: date) -> None:
        urls = NSEUrlBuilder.build_urls(trade_date=udiff_date)
        for key, value in urls.items():
            if value is None or value == "SKIP":
                continue
            assert value.startswith("https://"), (
                f"{key}: URL must start with https://, got {value!r}"
            )

    def test_keyword_only_enforcement(self) -> None:
        with pytest.raises(TypeError):
            NSEUrlBuilder.build_urls(date(2026, 3, 6))  # ty:ignore[missing-argument, too-many-positional-arguments]


class TestBhavcopyCutover:
    """
    Bhavcopy URL selection must switch cleanly at UDIFF_CUTOVER.
    """

    def test_udiff_cm_url_on_cutover_date(self, udiff_date_cutover: date) -> None:
        urls = NSEUrlBuilder.build_urls(trade_date=udiff_date_cutover)
        val = urls[FileKey.CM_BHAVCOPY_UDIFF]
        assert val is not None, "CM bhavcopy URL is None on cutover date."
        assert "BhavCopy_NSE_CM_0_0_0" in val, (
            f"Expected UDiFF CM pattern on cutover date, got {val!r}"
        )

    def test_udiff_fo_url_on_cutover_date(self, udiff_date_cutover: date) -> None:
        urls = NSEUrlBuilder.build_urls(trade_date=udiff_date_cutover)
        val = urls[FileKey.FO_BHAVCOPY_UDIFF]
        assert val is not None, "FO bhavcopy URL is None on cutover date."
        assert "BhavCopy_NSE_FO_0_0_0" in val, (
            f"Expected UDiFF FO pattern on cutover date, got {val!r}"
        )

    def test_legacy_cm_url_one_day_before_cutover(
        self, date_one_before_cutover: date
    ) -> None:
        urls = NSEUrlBuilder.build_urls(trade_date=date_one_before_cutover)
        val = urls[FileKey.CM_BHAVCOPY_UDIFF]
        assert val is not None, "CM bhavcopy URL is None one day before cutover."
        assert "historical/EQUITIES" in val, (
            f"Expected legacy CM path one day before cutover, got {val!r}"
        )

    def test_legacy_fo_url_one_day_before_cutover(
        self, date_one_before_cutover: date
    ) -> None:
        urls = NSEUrlBuilder.build_urls(trade_date=date_one_before_cutover)
        val = urls[FileKey.FO_BHAVCOPY_UDIFF]
        assert val is not None, "FO bhavcopy URL is None one day before cutover."
        assert "historical/fo" in val, (
            f"Expected legacy FO path one day before cutover, got {val!r}"
        )

    def test_legacy_cm_contains_correct_month_abbr(self, legacy_date_feb: date) -> None:
        urls = NSEUrlBuilder.build_urls(trade_date=legacy_date_feb)
        val = urls[FileKey.CM_BHAVCOPY_UDIFF]
        assert val is not None, "CM bhavcopy URL is None for legacy February date."
        assert "FEB" in val, (
            f"Expected 'FEB' month abbreviation in legacy CM URL, got {val!r}"
        )

    def test_legacy_cm_does_not_contain_numeric_month(
        self, legacy_date_feb: date
    ) -> None:
        urls = NSEUrlBuilder.build_urls(trade_date=legacy_date_feb)
        val = urls[FileKey.CM_BHAVCOPY_UDIFF]
        assert val is not None, "CM bhavcopy URL is None for legacy February date."
        assert "/02/" not in val, (
            f"Legacy CM URL must not use numeric month — got {val!r}"
        )


class TestConcreteUrls:
    """
    Spot-check fully-formed URLs against confirmed NSE patterns.
    These act as regression guards — if a format string changes, these fail loudly.
    All tests use udiff_date = date(2026, 3, 6).
    """

    def test_cm_bhavcopy_udiff_format(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_urls(trade_date=udiff_date)[FileKey.CM_BHAVCOPY_UDIFF]
        assert val is not None, "CM bhavcopy UDiFF URL is None."
        assert (
            val
            == f"{BASE_ARCHIVE}/content/cm/BhavCopy_NSE_CM_0_0_0_20260306_F_0000.csv.zip"
        ), f"CM bhavcopy UDiFF URL mismatch: {val!r}"

    def test_fo_bhavcopy_udiff_format(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_urls(trade_date=udiff_date)[FileKey.FO_BHAVCOPY_UDIFF]
        assert val is not None, "FO bhavcopy UDiFF URL is None."
        assert (
            val
            == f"{BASE_ARCHIVE}/content/fo/BhavCopy_NSE_FO_0_0_0_20260306_F_0000.csv.zip"
        ), f"FO bhavcopy UDiFF URL mismatch: {val!r}"

    def test_cm_market_activity_format(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_urls(trade_date=udiff_date)[
            FileKey.CM_MARKET_ACTIVITY
        ]
        assert val is not None, "CM market activity URL is None."
        assert val == f"{BASE_ARCHIVE}/archives/equities/mto/MTO_06032026.DAT", (
            f"CM market activity URL mismatch: {val!r}"
        )

    def test_cm_short_selling_format(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_urls(trade_date=udiff_date)[FileKey.CM_SHORT_SELLING]
        assert val is not None, "CM short selling URL is None."
        assert (
            val
            == f"{BASE_ARCHIVE}/archives/equities/shortSelling/shortselling_06032026.csv"
        ), f"CM short selling URL mismatch: {val!r}"

    def test_cm_52w_high_low_format(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_urls(trade_date=udiff_date)[FileKey.CM_52W_HIGH_LOW]
        assert val is not None, "CM 52w high/low URL is None."
        assert val == f"{BASE_ARCHIVE}/content/CM_52_wk_High_low_06032026.csv", (
            f"CM 52w high/low URL mismatch: {val!r}"
        )

    def test_fo_participant_oi_format(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_urls(trade_date=udiff_date)[FileKey.FO_PARTICIPANT_OI]
        assert val is not None, "FO participant OI URL is None."
        assert (
            val == f"{BASE_ARCHIVE2}/content/nsccl/fao_participant_oi_06032026.csv"
        ), f"FO participant OI URL mismatch: {val!r}"

    def test_fo_participant_vol_format(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_urls(trade_date=udiff_date)[
            FileKey.FO_PARTICIPANT_VOL
        ]
        assert val is not None, "FO participant vol URL is None."
        assert (
            val == f"{BASE_ARCHIVE2}/content/nsccl/fao_participant_vol_06032026.csv"
        ), f"FO participant vol URL mismatch: {val!r}"

    def test_fo_span_format(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_urls(trade_date=udiff_date)[FileKey.FO_SPAN]
        assert val is not None, "FO SPAN URL is None."
        assert val == f"{BASE_ARCHIVE}/archives/nsccl/span/nsccl.20260306.s.zip", (
            f"FO SPAN URL mismatch: {val!r}"
        )

    def test_fo_secban_dated_format(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_urls(trade_date=udiff_date)[FileKey.FO_SECBAN_DATED]
        assert val is not None, "FO secban dated URL is None."
        assert val == f"{BASE_ARCHIVE}/archives/fo/sec_ban/fo_secban_06032026.csv", (
            f"FO secban dated URL mismatch: {val!r}"
        )

    def test_fo_mwpl_format(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_urls(trade_date=udiff_date)[FileKey.FO_MWPL]
        assert val is not None, "FO MWPL URL is None."
        assert val == f"{BASE_ARCHIVE}/archives/nsccl/mwpl/combineoi_06032026.zip", (
            f"FO MWPL URL mismatch: {val!r}"
        )

    def test_etf_eod_format(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_urls(trade_date=udiff_date)[FileKey.ETF_EOD]
        assert val is not None, "ETF EoD URL is None."
        assert val == f"{BASE_MAIN}/api/etf?index=MW-ETF-06-Mar-2026.csv", (
            f"ETF EoD URL mismatch: {val!r}"
        )

    def test_index_snapshot_format(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_urls(trade_date=udiff_date)[FileKey.INDEX_SNAPSHOT]
        assert val is not None, "Index snapshot URL is None."
        assert val == f"{BASE_ARCHIVE}/content/indices/ind_close_all_06032026.csv", (
            f"Index snapshot URL mismatch: {val!r}"
        )

    def test_undated_cm_bulk_deals_url_contains_no_date(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_urls(trade_date=udiff_date)[FileKey.CM_BULK_DEALS]
        assert val is not None, "CM bulk deals URL is None."
        assert val == f"{BASE_ARCHIVE}/content/equities/bulk.csv", (
            f"CM bulk deals URL mismatch: {val!r}"
        )
        assert "06032026" not in val, (
            f"Undated URL must not contain a date component, got {val!r}"
        )

    def test_urls_stable_at_2005_boundary(self, date_2005: date) -> None:
        urls = NSEUrlBuilder.build_urls(trade_date=date_2005)
        assert set(urls.keys()) == set(FileKey), (
            f"Missing keys at 2005 boundary: {set(FileKey) - set(urls.keys())}"
        )
        for key, value in urls.items():
            if value is None or value == "SKIP":
                continue
            assert value.startswith("https://"), (
                f"{key}: URL must start with https:// at 2005 boundary, got {value!r}"
            )


class TestDomainRouting:
    """
    Each key must resolve to its correct base domain.
    """

    @pytest.mark.parametrize(
        "key",
        [
            FileKey.CM_BHAVCOPY_UDIFF,
            FileKey.CM_MARKET_ACTIVITY,
            FileKey.CM_BULK_DEALS,
            FileKey.CM_BLOCK_DEALS,
            FileKey.CM_SHORT_SELLING,
            FileKey.CM_52W_HIGH_LOW,
            FileKey.FO_BHAVCOPY_UDIFF,
            FileKey.FO_SPAN,
            FileKey.FO_MARKET_ACTIVITY,
            FileKey.FO_SECBAN_TODAY,
            FileKey.FO_SECBAN_DATED,
            FileKey.FO_MWPL,
            FileKey.INDEX_SNAPSHOT,
        ],
    )
    def test_uses_base_archive(self, key: FileKey, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_urls(trade_date=udiff_date)[key]
        assert val is not None, f"{key}: URL is None, expected {BASE_ARCHIVE} domain."
        assert val.startswith(BASE_ARCHIVE), (
            f"{key}: expected {BASE_ARCHIVE} domain, got {val!r}"
        )

    @pytest.mark.parametrize(
        "key",
        [
            FileKey.FO_PARTICIPANT_OI,
            FileKey.FO_PARTICIPANT_VOL,
        ],
    )
    def test_uses_base_archive2(self, key: FileKey, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_urls(trade_date=udiff_date)[key]
        assert val is not None, f"{key}: URL is None, expected {BASE_ARCHIVE2} domain."
        assert val.startswith(BASE_ARCHIVE2), (
            f"{key}: expected {BASE_ARCHIVE2} domain, got {val!r}"
        )

    def test_etf_uses_base_main(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_urls(trade_date=udiff_date)[FileKey.ETF_EOD]
        assert val is not None, f"ETF EoD URL is None, expected {BASE_MAIN} domain."
        assert val.startswith(BASE_MAIN), (
            f"ETF EoD: expected {BASE_MAIN} domain, got {val!r}"
        )


class TestBuildDatedFilename:
    def test_keyword_only_enforcement(self) -> None:
        with pytest.raises(TypeError):
            NSEUrlBuilder.build_dated_filename(FileKey.CM_BULK_DEALS, date(2026, 3, 6))  # ty:ignore[missing-argument, too-many-positional-arguments]

    def test_cm_bulk_deals(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_dated_filename(
            key=FileKey.CM_BULK_DEALS, trade_date=udiff_date
        )
        assert val is not None, "CM bulk deals dated filename is None."
        assert val == "bulk_06032026.csv", f"CM bulk deals filename mismatch: {val!r}"

    def test_cm_block_deals(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_dated_filename(
            key=FileKey.CM_BLOCK_DEALS, trade_date=udiff_date
        )
        assert val is not None, "CM block deals dated filename is None."
        assert val == "block_06032026.csv", f"CM block deals filename mismatch: {val!r}"

    def test_fo_secban_today(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_dated_filename(
            key=FileKey.FO_SECBAN_TODAY, trade_date=udiff_date
        )
        assert val is not None, "FO secban today dated filename is None."
        assert val == "fo_secban_today_06032026.csv", (
            f"FO secban today filename mismatch: {val!r}"
        )

    def test_fii_dii_nse(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_dated_filename(
            key=FileKey.FII_DII_NSE, trade_date=udiff_date
        )
        assert val is not None, "FII/DII NSE dated filename is None."
        assert val == "fii_dii_nse_06032026.csv", (
            f"FII/DII NSE filename mismatch: {val!r}"
        )

    def test_fii_dii_combined(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_dated_filename(
            key=FileKey.FII_DII_COMBINED, trade_date=udiff_date
        )
        assert val is not None, "FII/DII combined dated filename is None."
        assert val == "fii_dii_combined_06032026.csv", (
            f"FII/DII combined filename mismatch: {val!r}"
        )

    def test_etf_eod_saves_as_json(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_dated_filename(
            key=FileKey.ETF_EOD, trade_date=udiff_date
        )
        assert val is not None, "ETF EoD dated filename is None."
        assert val == "MW-ETF-06-Mar-2026.json", f"ETF EoD filename mismatch: {val!r}"
        assert val.endswith(".json"), (
            f"ETF EoD must save as .json (response is JSON payload), got {val!r}"
        )

    def test_corporate_actions(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_dated_filename(
            key=FileKey.CORPORATE_ACTIONS, trade_date=udiff_date
        )
        assert val is not None, "Corporate actions dated filename is None."
        assert val == "CF-CA-equities-06-Mar-2026.csv", (
            f"Corporate actions filename mismatch: {val!r}"
        )

    def test_dated_key_returns_none(self, udiff_date: date) -> None:
        val = NSEUrlBuilder.build_dated_filename(
            key=FileKey.CM_BHAVCOPY_UDIFF, trade_date=udiff_date
        )
        assert val is None, (
            f"CM bhavcopy UDiFF has a date in its URL — build_dated_filename should "
            f"return None, got {val!r}"
        )

    def test_all_undated_static_keys_return_a_filename(self, udiff_date: date) -> None:
        for key in FileKey.undated_static():
            val = NSEUrlBuilder.build_dated_filename(key=key, trade_date=udiff_date)
            assert val is not None, (
                f"{key} is in undated_static() but build_dated_filename returned None."
            )
            assert len(val) > 0, f"{key}: dated filename must not be empty."

    def test_no_undated_key_filename_collides_on_same_date(
        self, udiff_date: date
    ) -> None:
        filenames = [
            NSEUrlBuilder.build_dated_filename(key=key, trade_date=udiff_date)
            for key in FileKey.undated_static()
        ]
        assert len(filenames) == len(set(filenames)), (
            f"Filename collision between undated keys on {udiff_date}: {filenames}"
        )
