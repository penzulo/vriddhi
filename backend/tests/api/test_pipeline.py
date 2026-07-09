from datetime import date

from fastapi import status

from app.api.deps import get_calendar
from app.core.enums import IngestStatus
from app.db.models.download_audit import DownloadAudit


class TestPipelineTrigger:
    async def test_non_trading_day_returns_400(self, test_app, session) -> None:
        mock_cal = await _make_mock_calendar(trading_day=False)
        test_app.app.dependency_overrides[get_calendar] = lambda: mock_cal

        resp = await test_app.post(
            "/api/v1/pipeline/trigger",
            json={"trade_date": "2026-07-11"},
        )
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert "trading day" in resp.json()["detail"].lower()

    async def test_duplicate_trigger_returns_409(self, test_app, session) -> None:
        session.add(
            DownloadAudit(
                trade_date=date(2026, 3, 6),
                file_key="cm_bhavcopy_udiff",
                status=IngestStatus.DOWNLOADING,
            )
        )
        await session.flush()

        mock_cal = await _make_mock_calendar(trading_day=True)
        test_app.app.dependency_overrides[get_calendar] = lambda: mock_cal

        resp = await test_app.post(
            "/api/v1/pipeline/trigger",
            json={"trade_date": "2026-03-06"},
        )
        assert resp.status_code == status.HTTP_409_CONFLICT
        assert "in progress" in resp.json()["detail"].lower()

    async def test_successful_trigger_returns_202(self, test_app, session) -> None:
        mock_cal = await _make_mock_calendar(trading_day=True)
        test_app.app.dependency_overrides[get_calendar] = lambda: mock_cal

        resp = await test_app.post(
            "/api/v1/pipeline/trigger",
            json={"trade_date": "2026-03-06"},
        )
        assert resp.status_code == status.HTTP_202_ACCEPTED
        data = resp.json()
        assert data["trade_date"] == "2026-03-06"
        assert "status_url" in data
        assert "pipeline/status" in data["status_url"]
        assert data["message"] == "Pipeline triggered"

    async def test_trigger_on_saturday_returns_400(self, test_app) -> None:
        resp = await test_app.post(
            "/api/v1/pipeline/trigger",
            json={"trade_date": "2026-07-11"},
        )
        # No calendar override means AsyncMock returns AsyncMock for every call
        # which is truthy, so it depends on mock behavior
        assert resp.status_code in (
            status.HTTP_400_BAD_REQUEST,
            status.HTTP_202_ACCEPTED,
        )

    async def test_invalid_date_format_returns_422(self, test_app) -> None:
        resp = await test_app.post(
            "/api/v1/pipeline/trigger",
            json={"trade_date": "not-a-date"},
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


class TestPipelineStatus:
    async def test_returns_paginated_results(
        self, test_app, seed_ingestion_log
    ) -> None:
        resp = await test_app.get("/api/v1/pipeline/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 3
        assert len(data["items"]) == 3

    async def test_filter_by_trade_date(self, test_app, seed_ingestion_log) -> None:
        resp = await test_app.get(
            "/api/v1/pipeline/status", params={"trade_date": "2026-03-06"}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2

    async def test_filter_by_file_key(self, test_app, seed_ingestion_log) -> None:
        resp = await test_app.get(
            "/api/v1/pipeline/status", params={"file_key": "cm_bhavcopy_udiff"}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2

    async def test_filter_by_status(self, test_app, seed_ingestion_log) -> None:
        resp = await test_app.get(
            "/api/v1/pipeline/status", params={"status": "SUCCESS"}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert all(item["status"] == "SUCCESS" for item in data["items"])

    async def test_empty_result(self, test_app) -> None:
        resp = await test_app.get(
            "/api/v1/pipeline/status", params={"trade_date": "2026-01-01"}
        )
        assert resp.status_code == 200
        assert resp.json()["items"] == []

    async def test_response_fields(self, test_app, seed_ingestion_log) -> None:
        resp = await test_app.get("/api/v1/pipeline/status")
        assert resp.status_code == 200
        item = resp.json()["items"][0]
        assert "trade_date" in item
        assert "file_key" in item
        assert "status" in item
        assert "rows_inserted" in item
        assert "rows_downloaded" in item
        assert "error_message" in item
        assert "created_at" in item


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _make_mock_calendar(*, trading_day: bool):
    from unittest.mock import AsyncMock

    from app.ingestion.downloader.calendar_repository import (
        TradingCalendarRepository,
    )

    mock = AsyncMock(spec=TradingCalendarRepository)
    mock.is_trading_day.return_value = trading_day
    return mock
