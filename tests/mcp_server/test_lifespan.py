import asyncio

from femiscraper.mcp_server import server


def test_lifespan_inicializa_retriever(monkeypatch):
    calls = []

    def fake_build_retriever(session_factory):
        calls.append(session_factory)
        return object()

    monkeypatch.setattr(server, "build_retriever", fake_build_retriever)
    monkeypatch.setattr(server, "get_session_factory", lambda: object())

    async def run():
        async with server.lifespan(server.mcp):
            assert server.state.ready is True
            assert server.state.retriever is not None

    asyncio.run(run())

    assert len(calls) == 1


def test_health_endpoint_ok(monkeypatch):
    monkeypatch.setattr(server.state, "ready", True)
    monkeypatch.setattr(server.state, "retriever", object())

    response = asyncio.run(server.health(None))

    assert response.status_code == 200
    assert response.body == b'{"status":"ok"}'


def test_health_endpoint_503_durante_startup(monkeypatch):
    monkeypatch.setattr(server.state, "ready", False)
    monkeypatch.setattr(server.state, "retriever", None)

    response = asyncio.run(server.health(None))

    assert response.status_code == 503
    assert response.body == b'{"status":"starting"}'
