"""Marca de jurisdicción (`fuera_de_jujuy`): persistencia, cola y filtros."""

from datetime import date

import pytest

from femiscraper.storage.models import Noticia
from femiscraper.storage.repository import NoticiaRepository


def _crear(db_session, make_raw_article, url, *, tipo_caso=None, fuera=None,
           clasificacion="relevante", llm_model=None):
    repo = NoticiaRepository(db_session)
    repo.guardar(make_raw_article(url=url, titulo=f"Noticia {url}", fecha=date(2026, 1, 1)))
    noticia = db_session.query(Noticia).filter_by(url=url).one()
    noticia.clasificacion = clasificacion
    noticia.tipo_caso = tipo_caso
    noticia.fuera_de_jujuy = fuera
    noticia.llm_model = llm_model
    db_session.flush()
    return noticia


@pytest.mark.parametrize("tipo", ["femicidio", "tentativa", "contexto"])
def test_persistir_guarda_la_jurisdiccion_en_los_tres_tipos(db_session, make_raw_article, tipo):
    noticia = _crear(db_session, make_raw_article, "https://j.com/1")
    NoticiaRepository(db_session).persistir_extraccion(
        noticia.id, tipo_caso=tipo, score_tipo_caso=0.9, llm_model="m", fuera_de_jujuy=True
    )
    db_session.refresh(noticia)
    assert noticia.fuera_de_jujuy is True
    if tipo == "contexto":
        assert noticia.vinculo is None


@pytest.mark.parametrize("tipo", ["no_aplica", None])
def test_persistir_no_guarda_jurisdiccion_en_rechazos_ni_dudas(db_session, make_raw_article, tipo):
    noticia = _crear(db_session, make_raw_article, "https://j.com/1")
    NoticiaRepository(db_session).persistir_extraccion(
        noticia.id, tipo_caso=tipo, score_tipo_caso=0.9, llm_model="m", fuera_de_jujuy=True
    )
    db_session.refresh(noticia)
    assert noticia.fuera_de_jujuy is None


def test_persistir_sin_valor_deja_null(db_session, make_raw_article):
    noticia = _crear(db_session, make_raw_article, "https://j.com/1")
    NoticiaRepository(db_session).persistir_extraccion(
        noticia.id, tipo_caso="femicidio", score_tipo_caso=0.9, llm_model="m"
    )
    db_session.refresh(noticia)
    assert noticia.fuera_de_jujuy is None


def test_resetear_limpia_la_jurisdiccion(db_session, make_raw_article):
    noticia = _crear(db_session, make_raw_article, "https://j.com/1",
                     tipo_caso="femicidio", fuera=True, llm_model="m")
    NoticiaRepository(db_session).resetear_extraccion_llm()
    db_session.refresh(noticia)
    assert noticia.fuera_de_jujuy is None


def test_cola_jurisdiccion_solo_tipificadas_sin_marca(db_session, make_raw_article):
    pendiente = _crear(db_session, make_raw_article, "https://j.com/1", tipo_caso="contexto")
    marcada = _crear(db_session, make_raw_article, "https://j.com/2", tipo_caso="femicidio", fuera=False)
    sin_tipo = _crear(db_session, make_raw_article, "https://j.com/3")
    rechazada = _crear(db_session, make_raw_article, "https://j.com/4",
                       tipo_caso="no_aplica", clasificacion="irrelevante")
    urls = {n.url for n in NoticiaRepository(db_session).cola_jurisdiccion()}
    assert pendiente.url in urls
    assert not {marcada.url, sin_tipo.url, rechazada.url} & urls


def test_marcar_fuera_de_jujuy_no_toca_el_resto(db_session, make_raw_article):
    noticia = _crear(db_session, make_raw_article, "https://j.com/1", tipo_caso="femicidio")
    noticia.vinculo = "pareja"
    noticia.requiere_revision = True
    db_session.flush()
    NoticiaRepository(db_session).marcar_fuera_de_jujuy(noticia.id, True)
    db_session.refresh(noticia)
    assert noticia.fuera_de_jujuy is True
    assert (noticia.tipo_caso, noticia.vinculo, noticia.llm_model, noticia.requiere_revision) == (
        "femicidio", "pareja", None, True,
    )


@pytest.fixture
def tres(db_session, make_raw_article):
    return {
        "fuera": _crear(db_session, make_raw_article, "https://j.com/f", tipo_caso="femicidio", fuera=True),
        "jujuy": _crear(db_session, make_raw_article, "https://j.com/j", tipo_caso="femicidio", fuera=False),
        "nulo": _crear(db_session, make_raw_article, "https://j.com/n", tipo_caso="femicidio"),
    }


def _urls_de_prueba(noticias):
    return {n.url for n in noticias if n.url.startswith("https://j.com/")}


def test_filtro_false_excluye_fuera_y_conserva_indeterminadas(db_session, tres):
    repo = NoticiaRepository(db_session)
    filtros = dict(fecha_desde=date(2026, 1, 1), fecha_hasta=date(2026, 1, 1), fuera_de_jujuy=False)
    urls = _urls_de_prueba(repo.listar_por_filtros(**filtros, limit=200))
    assert urls == {tres["jujuy"].url, tres["nulo"].url}


def test_filtro_true_devuelve_solo_las_marcadas(db_session, tres):
    repo = NoticiaRepository(db_session)
    sin = dict(fecha_desde=date(2026, 1, 1), fecha_hasta=date(2026, 1, 1))
    urls = _urls_de_prueba(repo.listar_por_filtros(**sin, fuera_de_jujuy=True, limit=200))
    assert urls == {tres["fuera"].url}
    # el conteo usa el mismo filtro, y sin filtro están las tres
    assert repo.contar_por_filtros(**sin) - repo.contar_por_filtros(**sin, fuera_de_jujuy=True) == (
        repo.contar_por_filtros(**sin, fuera_de_jujuy=False)
    )
    assert len(_urls_de_prueba(repo.listar_por_filtros(**sin, limit=200))) == 3


def test_agregados_reparte_las_relevantes_por_jurisdiccion(db_session, tres, make_raw_article):
    _crear(db_session, make_raw_article, "https://j.com/irr", clasificacion="irrelevante")
    dia = date(2026, 1, 1)
    antes = NoticiaRepository(db_session).agregados(fecha_desde=dia, fecha_hasta=dia)["por_jurisdiccion"]
    assert set(antes) == {"fuera_de_jujuy", "en_jujuy", "sin_determinar"}
    assert antes["fuera_de_jujuy"] >= 1 and antes["en_jujuy"] >= 1 and antes["sin_determinar"] >= 1


def test_buscar_por_similitud_filtra_por_jurisdiccion(db_session, tres):
    from femiscraper.config import settings
    from femiscraper.storage.repository import _aplicar_filtros_similitud
    from sqlalchemy import select

    assert settings is not None
    base = select(Noticia.url).where(Noticia.url.like("https://j.com/%"))
    fuera = set(db_session.scalars(_aplicar_filtros_similitud(base, {"fuera_de_jujuy": True})))
    resto = set(db_session.scalars(_aplicar_filtros_similitud(base, {"fuera_de_jujuy": False})))
    assert fuera == {tres["fuera"].url}
    assert resto == {tres["jujuy"].url, tres["nulo"].url}
