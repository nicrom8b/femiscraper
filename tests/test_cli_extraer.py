import subprocess
import sys
from unittest import mock

import pytest

from femiscraper.llm.batch import extraer_pendientes
from femiscraper.llm.schemas import ResultadoExtraccion


def _run_extraer(*args):
    return subprocess.run(
        [sys.executable, "-m", "femiscraper.main", "extraer", *args],
        capture_output=True,
        text=True,
    )


def test_extraer_help_enumera_flags():
    res = _run_extraer("--help")
    assert res.returncode == 0
    for flag in ("--model", "--umbral", "--limit", "--dry-run", "--force"):
        assert flag in res.stdout


def test_extraer_sin_key_instanciar_falla_con_mensaje(monkeypatch):
    import femiscraper.llm.extractor as mod

    class _SinKey:
        LLM_MODEL = "x"
        LLM_BASE_URL = "http://x"
        OPENCODE_GO_API_KEY = None
        LLM_UMBRAL_CONFIANZA = 0.0

    monkeypatch.setattr(mod, "settings", _SinKey())
    from femiscraper.llm.extractor import ExtractorError, ExtractorLLM

    with pytest.raises(ExtractorError, match="OPENCODE_GO_API_KEY"):
        ExtractorLLM()


def test_extraer_batch_persiste_y_resume(db_session, make_raw_article):
    # crear una noticia relevante en cola
    from femiscraper.storage.models import Noticia
    from femiscraper.storage.repository import NoticiaRepository

    repo = NoticiaRepository(db_session)
    repo.guardar(make_raw_article(url="https://x.cli/1"))
    noticia = db_session.query(Noticia).filter_by(url="https://x.cli/1").one()
    noticia.clasificacion = "relevante"
    db_session.flush()

    with mock.patch("femiscraper.llm.batch.ExtractorLLM") as m_extractor, \
            mock.patch.object(
                NoticiaRepository, "cola_relevantes", return_value=[noticia]
            ):
        m_extractor.return_value._model = "openai/deepseek-v4-flash"
        m_extractor.return_value.extraer.return_value = ResultadoExtraccion(
            tipo_caso="femicidio",
            confianza=0.95,
            victima="María",
            agresor="Juan",
            vinculo="ex_pareja",
        )
        resumen = extraer_pendientes(db_session, limit=5)

    assert resumen["total"] == 1
    assert resumen["por_tipo_caso"] == {"femicidio": 1}
    assert resumen["con_ufem"] == 1
    assert resumen["abstenciones"] == 0

    db_session.refresh(noticia)
    assert noticia.tipo_caso == "femicidio"
    assert noticia.victimas == [{"nombre": "María", "edad": None}]


def test_extraer_batch_no_aborta_en_error(db_session, make_raw_article):
    from femiscraper.llm.extractor import ExtractorError
    from femiscraper.storage.models import Noticia
    from femiscraper.storage.repository import NoticiaRepository

    repo = NoticiaRepository(db_session)
    noticias = []
    for u in ("https://x.cli/err1", "https://x.cli/err2"):
        repo.guardar(make_raw_article(url=u))
        n = db_session.query(Noticia).filter_by(url=u).one()
        n.clasificacion = "relevante"
        noticias.append(n)
    db_session.flush()

    with mock.patch("femiscraper.llm.batch.ExtractorLLM") as m_extractor, \
            mock.patch.object(
                NoticiaRepository, "cola_relevantes", return_value=noticias
            ):
        m_extractor.return_value._model = "m"
        m_extractor.return_value.extraer.side_effect = ExtractorError("boom")
        resumen = extraer_pendientes(db_session, limit=5)

    assert resumen["total"] == 0
    assert resumen["errores"] == 2