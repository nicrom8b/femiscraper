from datetime import date
from types import SimpleNamespace

import pytest


@pytest.fixture
def make_noticia():
    def factory(**overrides):
        data = {
            "id": 1,
            "titulo": "Femicidio en San Pedro",
            "fuente": "pregon",
            "fecha": date(2025, 5, 1),
            "url": "https://example.com/noticia",
            "contenido": "Contenido de prueba sobre San Pedro",
            "clasificacion": "relevante",
            "departamento": "San Pedro",
            "score_clasificacion": 0.95,
            "tipo_caso": "femicidio",
            "requiere_revision": False,
            "fuera_de_jujuy": None,
            "victimas": [{"nombre": "A"}],
            "agresores": [{"nombre": "B"}],
            "lugares": [{"nombre": "San Pedro"}],
        }
        data.update(overrides)
        return SimpleNamespace(**data)

    return factory


class FakeSession:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def fake_session_factory():
    return FakeSession()
