class TestListCmEod:
    async def test_returns_paginated_results(self, test_app, seed_cm_eod) -> None:
        resp = await test_app.get("/api/v1/cm/eod")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 3
        assert len(data["items"]) == 3
        assert data["page"] == 1
        assert data["size"] == 100
        assert data["pages"] == 1

    async def test_filter_by_symbol_partial_match(self, test_app, seed_cm_eod) -> None:
        resp = await test_app.get("/api/v1/cm/eod", params={"symbol": "REL"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert len(data["items"]) == 2
        symbols = {item["symbol"] for item in data["items"]}
        assert symbols == {"RELIANCE"}

    async def test_filter_by_from_date(self, test_app, seed_cm_eod) -> None:
        resp = await test_app.get("/api/v1/cm/eod", params={"from": "2026-03-06"})
        assert resp.status_code == 200
        assert resp.json()["total"] == 2

    async def test_filter_by_to_date(self, test_app, seed_cm_eod) -> None:
        resp = await test_app.get("/api/v1/cm/eod", params={"to": "2026-03-05"})
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    async def test_empty_result(self, test_app) -> None:
        resp = await test_app.get("/api/v1/cm/eod", params={"symbol": "NONEXISTENT"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 0
        assert data["items"] == []

    async def test_pagination_page_1_size_1(self, test_app, seed_cm_eod) -> None:
        resp = await test_app.get("/api/v1/cm/eod", params={"page": 1, "size": 1})
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 3
        assert len(data["items"]) == 1
        assert data["page"] == 1
        assert data["size"] == 1
        assert data["pages"] == 3

    async def test_invalid_page_returns_422(self, test_app) -> None:
        resp = await test_app.get("/api/v1/cm/eod", params={"page": 0})
        assert resp.status_code == 422

    async def test_invalid_size_returns_422(self, test_app) -> None:
        resp = await test_app.get("/api/v1/cm/eod", params={"size": 999})
        assert resp.status_code == 422

    async def test_response_fields(self, test_app, seed_cm_eod) -> None:
        resp = await test_app.get("/api/v1/cm/eod", params={"size": 1})
        assert resp.status_code == 200
        item = resp.json()["items"][0]
        assert "symbol" in item
        assert "trade_date" in item
        assert "open" in item
        assert "high" in item
        assert "low" in item
        assert "close" in item
        assert "prev_close" in item
        assert "volume" in item
        assert "turnover" in item


class TestGetCmEodSymbol:
    async def test_returns_rows_for_symbol(self, test_app, seed_cm_eod) -> None:
        resp = await test_app.get("/api/v1/cm/eod/RELIANCE")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        assert all(item["symbol"] == "RELIANCE" for item in data)

    async def test_unknown_symbol_returns_empty_list(
        self, test_app, seed_cm_eod
    ) -> None:
        resp = await test_app.get("/api/v1/cm/eod/NONEXISTENT")
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_orders_by_trade_date_ascending(self, test_app, seed_cm_eod) -> None:
        resp = await test_app.get("/api/v1/cm/eod/RELIANCE")
        assert resp.status_code == 200
        dates = [item["trade_date"] for item in resp.json()]
        assert dates == sorted(dates)
