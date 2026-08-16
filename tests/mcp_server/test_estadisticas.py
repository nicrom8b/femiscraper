import asyncio
from datetime import date

from femiscraper.mcp_server import server
from tests.mcp_server.conftest import fake_session_factory


class FakeRepo:
    data = {
        "total": 2,
        "por_clasificacion": {"relevante": 1, "irrelevante": 1},
        "por_fuente": {"pregon": 2},
        "por_departamento": {"San Pedro": 2},
    }
    calls = []

    def __init__(self, session):
        pass

    def agregados(self, fecha_desde=None, fecha_hasta=None):
        self.calls.append((fecha_desde, fecha_hasta))
        return self.data


def test_estadisticas_sin_filtros(monkeypatch):
    FakeRepo.data = {
        "total": 2,
        "por_clasificacion": {"relevante": 1, "irrelevante": 1},
        "por_fuente": {"pregon": 2},
        "por_departamento": {"San Pedro": 2},
    }
    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    result = asyncio.run(server.estadisticas())

    assert result.total == 2
    assert result.por_clasificacion["relevante"] == 1


def test_estadisticas_con_fecha_desde(monkeypatch):
    FakeRepo.calls = []
    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    asyncio.run(server.estadisticas(fecha_desde=date(2025, 1, 1)))

    assert FakeRepo.calls[-1] == (date(2025, 1, 1), None)


def test_estadisticas_con_rango_completo(monkeypatch):
    FakeRepo.calls = []
    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    asyncio.run(server.estadisticas(fecha_desde=date(2025, 1, 1), fecha_hasta=date(2025, 12, 31)))

    assert FakeRepo.calls[-1] == (date(2025, 1, 1), date(2025, 12, 31))


def test_estadisticas_corpus_vacio(monkeypatch):
    FakeRepo.data = {
        "total": 0,
        "por_clasificacion": {},
        "por_fuente": {},
        "por_departamento": {},
    }
    monkeypatch.setattr(server.state, "session_factory", fake_session_factory)
    monkeypatch.setattr(server, "NoticiaRepository", FakeRepo)

    result = asyncio.run(server.estadisticas())

    assert result.total == 0
    assert result.por_clasificacion == {}
