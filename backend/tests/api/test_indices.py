class TestListIndices:
    async def test_returns_paginated_results(
        self, test_app, seed_index_snapshot
    ) -> None:
        resp = await test_app.get("/api/v1/indices")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert len(data["items"]) == 2
        assert data["page"] == 1

    async def test_filter_by_index_name(self, test_app, seed_index_snapshot) -> None:
        resp = await test_app.get("/api/v1/indices", params={"index_name": "NIFTY 50"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["items"][0]["index_name"] == "NIFTY 50"

    async def test_filter_by_from_date(self, test_app, seed_index_snapshot) -> None:
        resp = await test_app.get("/api/v1/indices", params={"from": "2026-03-06"})
        assert resp.status_code == 200
        assert resp.json()["total"] == 2

    async def test_empty_result(self, test_app) -> None:
        resp = await test_app.get(
            "/api/v1/indices", params={"index_name": "NONEXISTENT"}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["items"] == []
        assert data["total"] == 0

    async def test_pagination(self, test_app, seed_index_snapshot) -> None:
        resp = await test_app.get("/api/v1/indices", params={"page": 1, "size": 1})
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert len(data["items"]) == 1
        assert data["page"] == 1
        assert data["pages"] == 2

    async def test_response_fields(self, test_app, seed_index_snapshot) -> None:
        resp = await test_app.get("/api/v1/indices")
        assert resp.status_code == 200
        item = resp.json()["items"][0]
        assert "trade_date" in item
        assert "index_name" in item
        assert "open" in item
        assert "high" in item
        assert "low" in item
        assert "close" in item
        assert "pe_ratio" in item
        assert "pb_ratio" in item
        assert "div_yield" in item
