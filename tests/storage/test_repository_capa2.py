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


def test_cola_relevantes_solo_pendientes(db_session, make_raw_article):
    ya = _crear(db_session, make_raw_article, "https://a.com/1", tipo_caso="femicidio")
    sin = _crear(db_session, make_raw_article, "https://a.com/2")
    repo = NoticiaRepository(db_session)
    urls = {n.url for n in repo.cola_relevantes(solo_pendientes=True)}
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

def test_persistir_no_aplica_saca_la_noticia_de_la_cola(db_session, make_raw_article):
    """Un rechazo explícito se persiste y no vuelve a la cola en la corrida siguiente."""
    n = _crear(db_session, make_raw_article, "https://a.com/na")
    repo = NoticiaRepository(db_session)
    repo.persistir_extraccion(
        n.id,
        tipo_caso="no_aplica",
        score_tipo_caso=0.95,
        llm_model="openai/deepseek-v4-flash",
    )
    db_session.flush()
    assert n.tipo_caso == "no_aplica"
    urls = {x.url for x in repo.cola_relevantes(solo_pendientes=True)}
    assert n.url not in urls


def test_persistir_guarda_requiere_revision(db_session, make_raw_article):
    """La duda del modelo queda registrada y es distinguible de un rechazo."""
    n = _crear(db_session, make_raw_article, "https://a.com/duda")
    repo = NoticiaRepository(db_session)
    repo.persistir_extraccion(
        n.id,
        tipo_caso=None,
        score_tipo_caso=0.3,
        llm_model="openai/deepseek-v4-flash",
        requiere_revision=True,
    )
    db_session.flush()
    assert n.tipo_caso is None
    assert n.requiere_revision is True


def test_cola_pendientes_excluye_las_ya_procesadas_por_el_llm(db_session, make_raw_article):
    """Una abstención por duda no se reprocesa en cada corrida.

    Regresión: la cola miraba solo `tipo_caso IS NULL`, así que las noticias que
    el LLM ya había visto y dejado en NULL volvían a la cola indefinidamente.
    """
    dudosa = _crear(db_session, make_raw_article, "https://a.com/vista")
    nueva = _crear(db_session, make_raw_article, "https://a.com/nueva")
    repo = NoticiaRepository(db_session)
    repo.persistir_extraccion(
        dudosa.id,
        tipo_caso=None,
        score_tipo_caso=0.3,
        llm_model="openai/deepseek-v4-flash",
        requiere_revision=True,
    )
    db_session.flush()
    urls = {x.url for x in repo.cola_relevantes(solo_pendientes=True)}
    assert dudosa.url not in urls
    assert nueva.url in urls


def test_no_aplica_degrada_la_clasificacion_a_irrelevante(db_session, make_raw_article):
    """La capa 2 actúa como segundo filtro: corrige el falso positivo de la capa 1."""
    n = _crear(db_session, make_raw_article, "https://a.com/filtro")
    repo = NoticiaRepository(db_session)
    repo.persistir_extraccion(
        n.id,
        tipo_caso="no_aplica",
        score_tipo_caso=0.95,
        llm_model="openai/deepseek-v4-flash",
    )
    db_session.flush()
    assert n.clasificacion == "irrelevante"
    # el rechazo queda auditable: se sabe que lo decidió el LLM y con qué confianza
    assert n.tipo_caso == "no_aplica"
    assert n.llm_model == "openai/deepseek-v4-flash"


def test_no_aplica_saca_la_noticia_del_indice_rag(db_session, make_raw_article):
    """El índice RAG son los fragmentos, así que hay que borrarlos.

    Marcar `irrelevante` no alcanza: `buscar_por_similitud` solo aplica el
    filtro de clasificación si se lo pasan.
    """
    n = _crear(db_session, make_raw_article, "https://a.com/indice")
    repo = NoticiaRepository(db_session)
    repo.guardar_fragmentos(n.id, [("contenido", [0.1] * 768)], "intfloat/multilingual-e5-base")

    repo.persistir_extraccion(
        n.id,
        tipo_caso="no_aplica",
        score_tipo_caso=0.95,
        llm_model="openai/deepseek-v4-flash",
    )
    db_session.flush()
    assert n.fragmentos == []
    assert n.embedding_model is None
    assert n.embedding_at is None


def test_clasificacion_normal_no_toca_capa1_ni_embedding(db_session, make_raw_article):
    """Un `contexto` es un caso del tema: sigue relevante y sigue indexado."""
    n = _crear(db_session, make_raw_article, "https://a.com/ok")
    repo = NoticiaRepository(db_session)
    repo.guardar_fragmentos(n.id, [("contenido", [0.1] * 768)], "intfloat/multilingual-e5-base")

    repo.persistir_extraccion(
        n.id,
        tipo_caso="contexto",
        score_tipo_caso=0.9,
        llm_model="openai/deepseek-v4-flash",
    )
    db_session.flush()
    assert n.clasificacion == "relevante"
    assert len(n.fragmentos) == 1
    assert n.embedding_at is not None


def test_resetear_extraccion_llm_solo_toca_lo_automatico(db_session, make_raw_article):
    """Devuelve a la cola lo que extrajo el LLM, sin tocar las etiquetas manuales."""
    manual = _crear(db_session, make_raw_article, "https://a.com/man", tipo_caso="femicidio")
    auto = _crear(db_session, make_raw_article, "https://a.com/auto")
    repo = NoticiaRepository(db_session)
    repo.persistir_extraccion(
        auto.id, tipo_caso="contexto", score_tipo_caso=0.9,
        llm_model="openai/deepseek-v4-flash",
    )
    db_session.flush()

    n = repo.resetear_extraccion_llm()
    db_session.flush()

    assert n == 1
    assert auto.tipo_caso is None and auto.llm_model is None
    assert auto.score_tipo_caso is None
    # la manual queda intacta
    assert manual.tipo_caso == "femicidio"


def test_resetear_devuelve_las_no_aplica_a_relevante(db_session, make_raw_article):
    """El reset tiene que poder deshacer la degradación del segundo filtro."""
    n = _crear(db_session, make_raw_article, "https://a.com/reset-na")
    repo = NoticiaRepository(db_session)
    repo.persistir_extraccion(
        n.id, tipo_caso="no_aplica", score_tipo_caso=0.95,
        llm_model="openai/deepseek-v4-flash",
    )
    db_session.flush()
    assert n.clasificacion == "irrelevante"

    repo.resetear_extraccion_llm()
    db_session.flush()
    assert n.clasificacion == "relevante"
    assert n.tipo_caso is None


def test_persistir_ignora_ufem_si_no_es_un_caso(db_session, make_raw_article):
    """El invariante vale tambien en la capa de persistencia, no solo en el batch.

    Cualquier camino que escriba un `no_aplica` o un `contexto` con campos UFEM
    esta escribiendo datos que el modelo invento (medido en produccion).
    """
    n = _crear(db_session, make_raw_article, "https://a.com/ufem-guard")
    repo = NoticiaRepository(db_session)
    repo.persistir_extraccion(
        n.id,
        tipo_caso="contexto",
        score_tipo_caso=0.9,
        llm_model="openai/deepseek-v4-flash",
        victimas=[Victima(nombre="María", edad=None)],
        agresores=[Agresor(nombre="alguien")],
        campos_ufem={"vinculo": "pareja", "modalidad": "golpes"},
    )
    db_session.flush()
    assert not n.victimas
    assert not n.agresores
    assert n.vinculo is None
    assert n.modalidad is None
