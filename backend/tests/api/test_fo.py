class TestListFoEod:
    async def test_returns_paginated_results(self, test_app, seed_fo_eod) -> None:
        resp = await test_app.get("/api/v1/fo/eod")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert len(data["items"]) == 2
        assert data["page"] == 1

    async def test_filter_by_option_type(self, test_app, seed_fo_eod) -> None:
        resp = await test_app.get("/api/v1/fo/eod", params={"option_type": "CE"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["items"][0]["option_type"] == "CE"

    async def test_filter_by_symbol(self, test_app, seed_fo_eod) -> None:
        resp = await test_app.get("/api/v1/fo/eod", params={"symbol": "REL"})
        assert resp.status_code == 200
        assert resp.json()["total"] == 2

    async def test_empty_result(self, test_app) -> None:
        resp = await test_app.get("/api/v1/fo/eod", params={"symbol": "NONEXISTENT"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["items"] == []
        assert data["total"] == 0

    async def test_response_fields(self, test_app, seed_fo_eod) -> None:
        resp = await test_app.get("/api/v1/fo/eod")
        assert resp.status_code == 200
        item = resp.json()["items"][0]
        assert "symbol" in item
        assert "trade_date" in item
        assert "expiry_date" in item
        assert "option_type" in item
        assert "strike_price" in item
        assert "open_interest" in item
        assert "is_in_ban" in item


class TestListParticipantOi:
    async def test_returns_paginated_results(
        self, test_app, seed_participant_oi
    ) -> None:
        resp = await test_app.get("/api/v1/fo/participant-oi")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert len(data["items"]) == 2

    async def test_filter_by_participant(self, test_app, seed_participant_oi) -> None:
        resp = await test_app.get(
            "/api/v1/fo/participant-oi", params={"participant": "FII"}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["items"][0]["participant"] == "FII"

    async def test_filter_by_trade_date(self, test_app, seed_participant_oi) -> None:
        resp = await test_app.get(
            "/api/v1/fo/participant-oi", params={"trade_date": "2026-03-06"}
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 2

    async def test_empty_result(self, test_app) -> None:
        resp = await test_app.get(
            "/api/v1/fo/participant-oi", params={"trade_date": "2026-01-01"}
        )
        assert resp.status_code == 200
        assert resp.json()["items"] == []

    async def test_response_fields(self, test_app, seed_participant_oi) -> None:
        resp = await test_app.get("/api/v1/fo/participant-oi")
        assert resp.status_code == 200
        item = resp.json()["items"][0]
        assert "trade_date" in item
        assert "participant" in item
        assert "future_long" in item
        assert "future_short" in item
        assert "option_call_long" in item
        assert "option_call_short" in item
        assert "total_long" in item
        assert "total_short" in item
