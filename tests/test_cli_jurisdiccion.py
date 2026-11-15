import subprocess
import sys
from unittest import mock

import pytest

from femiscraper.llm.batch import (
    format_resumen_jurisdiccion,
    marcar_jurisdiccion_pendientes,
)
from femiscraper.llm.extractor import ExtractorError
from femiscraper.storage.models import Noticia
from femiscraper.storage.repository import NoticiaRepository

# El batch hace commit: las filas de estos tests hay que borrarlas a mano.
_PREFIJO_URL = "https://x.jur/"


@pytest.fixture(autouse=True)
def limpiar_noticias_de_prueba(db_session):
    yield
    from sqlalchemy import delete

    db_session.rollback()
    db_session.execute(delete(Noticia).where(Noticia.url.like(f"{_PREFIJO_URL}%")))
    db_session.commit()


def _noticia(db_session, make_raw_article, n, tipo="femicidio"):
    url = f"{_PREFIJO_URL}{n}"
    NoticiaRepository(db_session).guardar(make_raw_article(url=url, titulo=f"Nota {n}"))
    noticia = db_session.query(Noticia).filter_by(url=url).one()
    noticia.clasificacion = "relevante"
    noticia.tipo_caso = tipo
    noticia.vinculo = "pareja"
    db_session.flush()
    return noticia


def test_jurisdiccion_help_enumera_flags():
    r = subprocess.run(
        [sys.executable, "-m", "femiscraper.main", "jurisdiccion", "--help"],
        capture_output=True, text=True,
    )
    assert r.returncode == 0
    for flag in ("--limit", "--hilos", "--dry-run", "--model"):
        assert flag in r.stdout


def test_batch_marca_los_tres_estados_y_no_aborta_en_error(db_session, make_raw_article):
    notas = [_noticia(db_session, make_raw_article, i) for i in range(4)]
    respuestas = {"Nota 0": True, "Nota 1": False, "Nota 2": None}

    def ubicar(titulo, contenido):
        if titulo == "Nota 3":
            raise ExtractorError("boom")
        return respuestas[titulo]

    with mock.patch("femiscraper.llm.batch.ExtractorLLM") as m_extractor, \
            mock.patch.object(NoticiaRepository, "cola_jurisdiccion", return_value=notas):
        m_extractor.return_value.ubicar.side_effect = ubicar
        resumen = marcar_jurisdiccion_pendientes(db_session, hilos=2)

    assert resumen == {"total": 3, "fuera": 1, "en_jujuy": 1, "sin_determinar": 1, "errores": 1}
    for nota in notas:
        db_session.refresh(nota)
    assert [n.fuera_de_jujuy for n in notas] == [True, False, None, None]
    # no toca la clasificación ni lo extraído
    assert {(n.tipo_caso, n.vinculo, n.llm_model) for n in notas} == {("femicidio", "pareja", None)}


def test_batch_rechaza_hilos_invalidos(db_session):
    with pytest.raises(ValueError, match="hilos"):
        marcar_jurisdiccion_pendientes(db_session, hilos=0)


def test_resumen_legible():
    texto = format_resumen_jurisdiccion(
        {"total": 10, "fuera": 2, "en_jujuy": 7, "sin_determinar": 1, "errores": 3}
    )
    assert "10 noticias" in texto
    assert "fuera de Jujuy: 2" in texto
    assert "sin determinar: 1" in texto
    assert "errores: 3" in texto
