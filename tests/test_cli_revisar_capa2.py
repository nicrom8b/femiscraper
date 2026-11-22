import subprocess
import sys

import pytest
from sqlalchemy import delete, select

from femiscraper.storage.models import Noticia, RevisionCapa2
from femiscraper.storage.repository import NoticiaRepository

# El CLI hace commit: las filas de estos tests se borran a mano (las revisiones
# caen por ON DELETE CASCADE).
_PREFIJO_URL = "https://rev.cli/"


@pytest.fixture(autouse=True)
def limpiar(db_session):
    yield
    db_session.rollback()
    db_session.execute(delete(Noticia).where(Noticia.url.like(f"{_PREFIJO_URL}%")))
    db_session.commit()


def _run(*args):
    return subprocess.run(
        [sys.executable, "-m", "femiscraper.main", "revisar-capa2", *args],
        capture_output=True,
        text=True,
    )


def _nota(db_session, make_raw_article, sufijo, **campos):
    _, n = NoticiaRepository(db_session).guardar(make_raw_article(url=f"{_PREFIJO_URL}{sufijo}"))
    for k, v in campos.items():
        setattr(n, k, v)
    db_session.commit()
    return n.id


def _estado(db_session, id):
    db_session.expire_all()
    n = db_session.get(Noticia, id)
    revs = list(db_session.scalars(select(RevisionCapa2).where(RevisionCapa2.noticia_id == id)))
    return n, revs


def test_help_lista_los_subcomandos():
    res = _run("--help")
    assert res.returncode == 0
    for sub in ("cola", "muestra", "corregir", "confirmar", "indicadores", "exportar"):
        assert sub in res.stdout


def test_corregir_imprime_antes_y_despues(db_session, make_raw_article):
    id = _nota(db_session, make_raw_article, "duda", clasificacion="relevante",
               requiere_revision=True, llm_model="m")

    res = _run("corregir", "--id", str(id), "--tipo", "tentativa",
               "--origen", "cola_priorizada", "--por", "jr")

    assert res.returncode == 0, res.stderr
    assert "antes:" in res.stdout and "después:" in res.stdout and "tentativa" in res.stdout
    n, revs = _estado(db_session, id)
    assert (n.tipo_caso, n.tipo_caso_origen, n.requiere_revision) == ("tentativa", "manual", False)
    assert len(revs) == 1


def test_muestra_aleatoria_sin_semilla_sale_con_1_sin_escribir(db_session, make_raw_article):
    id = _nota(db_session, make_raw_article, "rechazo", clasificacion="irrelevante",
               tipo_caso="no_aplica", llm_model="m")

    res = _run("confirmar", "--id", str(id), "--origen", "muestra_aleatoria", "--por", "jr")

    assert res.returncode == 1
    assert "semilla" in res.stderr
    n, revs = _estado(db_session, id)
    assert (n.tipo_caso_origen, n.llm_model, revs) == ("llm", "m", [])


def test_confirmar_algo_que_no_es_rechazo_sale_con_1(db_session, make_raw_article):
    id = _nota(db_session, make_raw_article, "fem", clasificacion="relevante",
               tipo_caso="femicidio", llm_model="m")

    res = _run("confirmar", "--id", str(id), "--origen", "puntual", "--por", "jr")

    assert res.returncode == 1
    n, revs = _estado(db_session, id)
    assert (n.tipo_caso, revs) == ("femicidio", [])


def test_exportar_rechaza_el_set_dorado():
    res = _run("exportar", "--salida", "dataset_tipo_caso.csv")
    assert res.returncode == 1
    assert "congelado" in res.stderr
