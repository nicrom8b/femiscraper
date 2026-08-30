import subprocess
import sys
from unittest import mock

import pytest

from femiscraper.llm.batch import extraer_pendientes
from femiscraper.llm.schemas import ResultadoExtraccion


# `extraer_pendientes` hace commit (es un batch job), así que el rollback del
# fixture `db_session` no alcanza: las filas de estos tests hay que borrarlas.
_PREFIJO_URL = "https://x.cli/"


@pytest.fixture(autouse=True)
def limpiar_noticias_de_prueba(db_session):
    yield
    from sqlalchemy import delete

    from femiscraper.storage.models import Noticia

    db_session.execute(
        delete(Noticia).where(Noticia.url.like(f"{_PREFIJO_URL}%"))
    )
    db_session.commit()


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

def _noticia_relevante(db_session, make_raw_article, url):
    from femiscraper.storage.models import Noticia
    from femiscraper.storage.repository import NoticiaRepository

    NoticiaRepository(db_session).guardar(make_raw_article(url=url))
    noticia = db_session.query(Noticia).filter_by(url=url).one()
    noticia.clasificacion = "relevante"
    db_session.flush()
    return noticia


def test_batch_separa_rechazos_de_dudas(db_session, make_raw_article):
    """El resumen distingue `no_aplica` (rechazo) de la abstención por duda."""
    from femiscraper.storage.repository import NoticiaRepository

    rechazo = _noticia_relevante(db_session, make_raw_article, "https://x.cli/na")
    duda = _noticia_relevante(db_session, make_raw_article, "https://x.cli/duda")

    resultados = {
        rechazo.id: ResultadoExtraccion(tipo_caso="no_aplica", confianza=0.95),
        duda.id: ResultadoExtraccion(
            tipo_caso=None, confianza=0.3, requiere_revision=True
        ),
    }

    with mock.patch("femiscraper.llm.batch.ExtractorLLM") as m_extractor, \
            mock.patch.object(
                NoticiaRepository, "cola_relevantes", return_value=[rechazo, duda]
            ):
        m_extractor.return_value._model = "openai/deepseek-v4-flash"
        m_extractor.return_value.extraer.side_effect = [
            resultados[rechazo.id],
            resultados[duda.id],
        ]
        resumen = extraer_pendientes(db_session)

    assert resumen["no_aplica"] == 1
    assert resumen["abstenciones"] == 1
    assert "no_aplica" not in resumen["por_tipo_caso"]


def test_batch_persiste_la_duda_como_requiere_revision(db_session, make_raw_article):
    """La duda queda marcada en la fila, no solo contada en el resumen."""
    from femiscraper.storage.repository import NoticiaRepository

    duda = _noticia_relevante(db_session, make_raw_article, "https://x.cli/duda2")

    with mock.patch("femiscraper.llm.batch.ExtractorLLM") as m_extractor, \
            mock.patch.object(
                NoticiaRepository, "cola_relevantes", return_value=[duda]
            ):
        m_extractor.return_value._model = "openai/deepseek-v4-flash"
        m_extractor.return_value.extraer.return_value = ResultadoExtraccion(
            tipo_caso=None, confianza=0.3, requiere_revision=True
        )
        extraer_pendientes(db_session)

    db_session.refresh(duda)
    assert duda.tipo_caso is None
    assert duda.requiere_revision is True
    assert duda.llm_model == "openai/deepseek-v4-flash"


def test_resumen_muestra_rechazos_y_dudas_por_separado():
    """El operador tiene que ver cuántas se rechazaron vs cuántas quedaron dudosas."""
    from femiscraper.llm.batch import format_resumen_extraccion

    salida = format_resumen_extraccion({
        "total": 10,
        "por_tipo_caso": {"contexto": 5, "femicidio": 2},
        "no_aplica": 2,
        "abstenciones": 1,
        "con_ufem": 2,
        "errores": 0,
    })
    assert "no_aplica: 2" in salida
    assert "abstenciones (revisión manual): 1" in salida
    assert "contexto: 5" in salida


def test_extraer_help_documenta_reset_llm():
    res = _run_extraer("--help")
    assert res.returncode == 0
    assert "--reset-llm" in res.stdout


def test_batch_loguea_progreso(db_session, make_raw_article, caplog):
    """Una corrida de 100 tarda ~40 min sin decir en cuál va. Que loguee."""
    import logging

    from femiscraper.storage.repository import NoticiaRepository

    noticias = [
        _noticia_relevante(db_session, make_raw_article, f"https://x.cli/p{i}")
        for i in range(12)
    ]

    with mock.patch("femiscraper.llm.batch.ExtractorLLM") as m_extractor, \
            mock.patch.object(
                NoticiaRepository, "cola_relevantes", return_value=noticias
            ):
        m_extractor.return_value._model = "openai/deepseek-v4-flash"
        m_extractor.return_value.extraer.return_value = ResultadoExtraccion(
            tipo_caso="contexto", confianza=0.9
        )
        with caplog.at_level(logging.INFO, logger="femiscraper.llm.batch"):
            extraer_pendientes(db_session)

    mensajes = [r.getMessage() for r in caplog.records]
    assert any("10/12" in m for m in mensajes), mensajes


def test_no_persiste_ufem_si_no_es_un_caso(db_session, make_raw_article):
    """Los campos UFEM son solo de `femicidio`/`tentativa` (lo dice el prompt).

    Medido en produccion: sobre las rechazadas el modelo invento el nombre de la
    victima (3 de 4 "Maria", que no aparece en el texto). En las de femicidio no
    alucino ni una vez. Se corta en el codigo, que es determinista.
    """
    from femiscraper.storage.repository import NoticiaRepository

    n = _noticia_relevante(db_session, make_raw_article, "https://x.cli/sinufem")

    with mock.patch("femiscraper.llm.batch.ExtractorLLM") as m_extractor, \
            mock.patch.object(
                NoticiaRepository, "cola_relevantes", return_value=[n]
            ):
        m_extractor.return_value._model = "openai/deepseek-v4-flash"
        m_extractor.return_value.extraer.return_value = ResultadoExtraccion(
            tipo_caso="no_aplica", confianza=0.98,
            victima="María", agresor="alguien", vinculo="pareja",
            modalidad="golpes", departamento="Palpalá",
        )
        resumen = extraer_pendientes(db_session)

    db_session.refresh(n)
    assert not n.victimas
    assert not n.agresores
    assert n.vinculo is None
    assert n.modalidad is None
    assert n.departamento is None
    assert resumen["con_ufem"] == 0
