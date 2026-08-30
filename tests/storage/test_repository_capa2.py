import pytest

from femiscraper.storage.models import Noticia
from femiscraper.storage.repository import NoticiaRepository
from femiscraper.storage.schemas import Agresor, Victima


def _crear(
    db_session,
    make_raw_article,
    url,
    clasificacion="relevante",
    tipo_caso=None,
):
    repo = NoticiaRepository(db_session)
    repo.guardar(
        make_raw_article(url=url, titulo=f"Noticia {url}", fecha=__import__("datetime").date(2026, 1, 1))
    )
    noticia = db_session.query(Noticia).filter_by(url=url).one()
    noticia.clasificacion = clasificacion
    if tipo_caso:
        noticia.tipo_caso = tipo_caso
    db_session.flush()
    return noticia


def test_cola_relevantes_excluye_irrelevantes(db_session, make_raw_article):
    irr = _crear(db_session, make_raw_article, "https://a.com/1", clasificacion="irrelevante")
    rel = _crear(db_session, make_raw_article, "https://a.com/2", clasificacion="relevante")
    repo = NoticiaRepository(db_session)
    urls = {n.url for n in repo.cola_relevantes()}
    assert irr.url not in urls
    assert rel.url in urls


def test_cola_relevantes_solo_sin_tipo_caso(db_session, make_raw_article):
    ya = _crear(db_session, make_raw_article, "https://a.com/1", tipo_caso="femicidio")
    sin = _crear(db_session, make_raw_article, "https://a.com/2")
    repo = NoticiaRepository(db_session)
    urls = {n.url for n in repo.cola_relevantes(solo_sin_tipo_caso=True)}
    assert ya.url not in urls
    assert sin.url in urls


def test_persistir_extraccion_escribe_todo(db_session, make_raw_article):
    noticia = _crear(db_session, make_raw_article, "https://a.com/1")
    repo = NoticiaRepository(db_session)
    repo.persistir_extraccion(
        noticia.id,
        tipo_caso="femicidio",
        score_tipo_caso=0.95,
        llm_model="openai/deepseek-v4-flash",
        victimas=[Victima(nombre="María", edad=42)],
        agresores=[Agresor(nombre="Juan")],
        campos_ufem={"vinculo": "ex_pareja", "modalidad": "golpes"},
    )
    db_session.refresh(noticia)
    assert noticia.tipo_caso == "femicidio"
    assert noticia.score_tipo_caso == 0.95
    assert noticia.llm_model == "openai/deepseek-v4-flash"
    assert noticia.llm_fecha_extraccion is not None
    assert noticia.victimas == [{"nombre": "María", "edad": 42}]
    assert noticia.vinculo == "ex_pareja"
    assert noticia.modalidad == "golpes"


def test_persistir_no_sobrescribe_manual_sin_force(db_session, make_raw_article):
    noticia = _crear(
        db_session, make_raw_article, "https://a.com/1", tipo_caso="femicidio"
    )
    repo = NoticiaRepository(db_session)
    repo.persistir_extraccion(
        noticia.id,
        tipo_caso="contexto",
        score_tipo_caso=0.9,
        llm_model="openai/deepseek-v4-flash",
    )
    db_session.refresh(noticia)
    assert noticia.tipo_caso == "femicidio"
    assert noticia.score_tipo_caso is None
    assert noticia.llm_model is None


def test_persistir_force_sobrescribe_manual(db_session, make_raw_article):
    noticia = _crear(
        db_session, make_raw_article, "https://a.com/1", tipo_caso="femicidio"
    )
    repo = NoticiaRepository(db_session)
    repo.persistir_extraccion(
        noticia.id,
        tipo_caso="contexto",
        score_tipo_caso=0.9,
        llm_model="openai/deepseek-v4-flash",
        force=True,
    )
    db_session.refresh(noticia)
    assert noticia.tipo_caso == "contexto"
    assert noticia.score_tipo_caso == 0.9


def test_persistir_abstencion_deja_tipo_caso_null(db_session, make_raw_article):
    noticia = _crear(db_session, make_raw_article, "https://a.com/1")
    repo = NoticiaRepository(db_session)
    repo.persistir_extraccion(
        noticia.id,
        tipo_caso=None,
        score_tipo_caso=0.5,
        llm_model="openai/deepseek-v4-flash",
    )
    db_session.refresh(noticia)
    assert noticia.tipo_caso is None
    assert noticia.score_tipo_caso == 0.5
    assert noticia.llm_model == "openai/deepseek-v4-flash"


def test_persistir_rechaza_irrelevante(db_session, make_raw_article):
    noticia = _crear(
        db_session, make_raw_article, "https://a.com/1", clasificacion="irrelevante"
    )
    repo = NoticiaRepository(db_session)
    with pytest.raises(ValueError, match="invariante"):
        repo.persistir_extraccion(
            noticia.id,
            tipo_caso="femicidio",
            score_tipo_caso=0.9,
            llm_model="x",
        )