"""Tabla `noticia_fragmentos`: persistencia, estado de indexado y búsqueda agrupada."""

import math
from datetime import date

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from femiscraper.config import settings
from femiscraper.storage.models import Noticia, NoticiaFragmento
from femiscraper.storage.repository import NoticiaRepository

DIM = settings.EMBEDDING_DIM
FUENTE = "test_fragmentos"  # aísla estos tests del resto del corpus de dev


def _vec(distancia: float, eje: int) -> list[float]:
    """Vector unitario a `distancia` coseno de la consulta `_consulta()`."""
    a = 1.0 - distancia
    v = [0.0] * DIM
    v[0] = a
    v[eje] = math.sqrt(max(0.0, 1.0 - a * a))
    return v


def _consulta() -> list[float]:
    v = [0.0] * DIM
    v[0] = 1.0
    return v


def _nota(db_session, make_raw_article, slug: str, *, fuente: str = FUENTE, fecha=date(2025, 6, 1)):
    repo = NoticiaRepository(db_session)
    _, n = repo.guardar(
        make_raw_article(url=f"https://frag-test.com/{slug}", fuente=fuente, fecha=fecha)
    )
    assert n is not None
    n.clasificacion = "relevante"
    db_session.flush()
    return n


def _fragmentos(db_session, noticia_id: int) -> list[NoticiaFragmento]:
    return list(
        db_session.scalars(
            select(NoticiaFragmento)
            .where(NoticiaFragmento.noticia_id == noticia_id)
            .order_by(NoticiaFragmento.orden)
        )
    )


@pytest.fixture
def fragmentos_activos(monkeypatch):
    monkeypatch.setattr(settings, "FRAGMENTOS_ACTIVOS", True)


# --- guardar_fragmentos -----------------------------------------------------

def test_guardar_fragmentos_persiste_y_marca_indexada(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, "guardar")

    repo.guardar_fragmentos(n.id, [("uno", _vec(0.1, 1)), ("dos", _vec(0.2, 2))], "modelo-x")

    frags = _fragmentos(db_session, n.id)
    assert [(f.orden, f.texto, f.embedding_model) for f in frags] == [
        (0, "uno", "modelo-x"),
        (1, "dos", "modelo-x"),
    ]
    assert n.embedding_model == "modelo-x"
    assert n.embedding_at is not None
    assert n.embedding is None


def test_guardar_fragmentos_reemplaza_los_anteriores(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, "reemplazo")
    repo.guardar_fragmentos(n.id, [(f"v{i}", _vec(0.1, i + 1)) for i in range(4)], "m")

    repo.guardar_fragmentos(n.id, [("a", _vec(0.1, 1)), ("b", _vec(0.1, 2))], "m")

    assert [(f.orden, f.texto) for f in _fragmentos(db_session, n.id)] == [(0, "a"), (1, "b")]


def test_guardar_fragmentos_dim_incorrecta_no_modifica(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, "dim")
    repo.guardar_fragmentos(n.id, [("previo", _vec(0.1, 1))], "m")

    with pytest.raises(ValueError, match="dim"):
        repo.guardar_fragmentos(n.id, [("ok", _vec(0.1, 1)), ("malo", [0.0] * 1024)], "m")

    assert [f.texto for f in _fragmentos(db_session, n.id)] == ["previo"]


def test_guardar_fragmentos_lista_vacia_falla(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, "vacia")

    with pytest.raises(ValueError):
        repo.guardar_fragmentos(n.id, [], "m")


def test_orden_duplicado_se_rechaza(db_session, make_raw_article):
    n = _nota(db_session, make_raw_article, "duplicado")
    db_session.add(
        NoticiaFragmento(noticia_id=n.id, orden=0, texto="a", embedding=_vec(0.1, 1), embedding_model="m")
    )
    db_session.flush()

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                NoticiaFragmento(
                    noticia_id=n.id, orden=0, texto="b", embedding=_vec(0.1, 2), embedding_model="m"
                )
            )
            db_session.flush()


def test_borrar_la_nota_borra_sus_fragmentos(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, "cascada")
    repo.guardar_fragmentos(n.id, [(f"v{i}", _vec(0.1, i + 1)) for i in range(3)], "m")
    nid = n.id
    db_session.expunge_all()

    db_session.execute(delete(Noticia).where(Noticia.id == nid))

    assert _fragmentos(db_session, nid) == []


# --- estado de indexado -----------------------------------------------------

def test_quitar_del_indice_borra_fragmentos_y_estado(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, "quitar")
    n.embedding = _vec(0.1, 1)
    repo.guardar_fragmentos(n.id, [("a", _vec(0.1, 1)), ("b", _vec(0.1, 2))], "m")

    repo.quitar_del_indice(n.id)

    assert _fragmentos(db_session, n.id) == []
    assert n.embedding is None and n.embedding_model is None and n.embedding_at is None


def test_no_aplica_saca_la_nota_del_indice(db_session, make_raw_article, fragmentos_activos):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, "no-aplica")
    repo.guardar_fragmentos(n.id, [(f"v{i}", _vec(0.01, i + 1)) for i in range(3)], "m")

    repo.persistir_extraccion(
        n.id, tipo_caso="no_aplica", score_tipo_caso=0.9, requiere_revision=False, llm_model="llm"
    )

    assert _fragmentos(db_session, n.id) == []
    assert n.embedding_at is None
    encontrados = repo.buscar_por_similitud(_consulta(), top_k=50, filtros={"fuente": FUENTE})
    assert n.id not in [x.id for x, _ in encontrados]


def test_pendientes_usa_embedding_at(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    vieja = _nota(db_session, make_raw_article, "pend-vieja")
    vieja.embedding = _vec(0.1, 1)  # vector viejo, sin estado de indexado
    indexada = _nota(db_session, make_raw_article, "pend-indexada")
    repo.guardar_fragmentos(indexada.id, [("a", _vec(0.1, 1))], "m")
    db_session.flush()

    ids = {n.id for n in repo.pendientes_de_embedding()}

    assert vieja.id in ids
    assert indexada.id not in ids


def test_pendientes_con_reindexar_incluye_las_indexadas(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    indexada = _nota(db_session, make_raw_article, "reidx-indexada")
    repo.guardar_fragmentos(indexada.id, [("a", _vec(0.1, 1))], "m")
    pendiente = _nota(db_session, make_raw_article, "reidx-pendiente")

    ids = {n.id for n in repo.pendientes_de_embedding(reindexar=True)}

    assert {indexada.id, pendiente.id} <= ids


# --- búsqueda agrupada por nota ----------------------------------------------

def test_cada_nota_aparece_una_sola_vez(db_session, make_raw_article, fragmentos_activos):
    repo = NoticiaRepository(db_session)
    acaparadora = _nota(db_session, make_raw_article, "una-vez-top")
    # 60 fragmentos muy cercanos: más que el sobre-muestreo inicial (40)
    repo.guardar_fragmentos(
        acaparadora.id, [(f"f{i}", _vec(0.01 + i * 0.0001, i + 1)) for i in range(60)], "m"
    )
    for i in range(20):
        n = _nota(db_session, make_raw_article, f"una-vez-{i}")
        repo.guardar_fragmentos(n.id, [("f", _vec(0.3 + i * 0.01, 100 + i))], "m")

    result = repo.buscar_por_similitud(_consulta(), top_k=5, filtros={"fuente": FUENTE})

    ids = [n.id for n, _ in result]
    assert len(ids) == 5
    assert len(set(ids)) == 5
    assert ids[0] == acaparadora.id
    distancias = [d for _, d in result]
    assert distancias == sorted(distancias)


def test_distancia_es_la_del_mejor_fragmento(db_session, make_raw_article, fragmentos_activos):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, "mejor")
    repo.guardar_fragmentos(
        n.id, [("a", _vec(0.30, 1)), ("b", _vec(0.12, 2)), ("c", _vec(0.45, 3))], "m"
    )

    result = repo.buscar_por_similitud(_consulta(), top_k=5, filtros={"fuente": FUENTE})

    assert [(x.id, round(d, 4)) for x, d in result] == [(n.id, 0.12)]


def test_coincidencia_en_el_ultimo_fragmento(db_session, make_raw_article, fragmentos_activos):
    repo = NoticiaRepository(db_session)
    larga = _nota(db_session, make_raw_article, "final-larga")
    repo.guardar_fragmentos(
        larga.id,
        [(f"f{i}", _vec(0.9, i + 1)) for i in range(5)] + [("final", _vec(0.05, 9))],
        "m",
    )
    otra = _nota(db_session, make_raw_article, "final-otra")
    repo.guardar_fragmentos(otra.id, [("f", _vec(0.4, 20))], "m")

    result = repo.buscar_por_similitud(_consulta(), top_k=2, filtros={"fuente": FUENTE})

    assert [x.id for x, _ in result] == [larga.id, otra.id]
    assert round(result[0][1], 4) == 0.05


def test_filtro_selectivo_devuelve_top_k_completo(db_session, make_raw_article, fragmentos_activos):
    repo = NoticiaRepository(db_session)
    # 80 notas que NO cumplen el filtro y están más cerca de la consulta
    for i in range(80):
        n = _nota(db_session, make_raw_article, f"sel-ruido-{i}", fuente=f"{FUENTE}_ruido")
        repo.guardar_fragmentos(n.id, [("f", _vec(0.01 + i * 0.001, i + 1))], "m")
    cumplen = []
    for i in range(8):
        n = _nota(db_session, make_raw_article, f"sel-ok-{i}", fecha=date(2026, 2, 1))
        repo.guardar_fragmentos(n.id, [("f", _vec(0.5 + i * 0.01, 200 + i))], "m")
        cumplen.append(n.id)
    vieja = _nota(db_session, make_raw_article, "sel-vieja", fecha=date(2025, 2, 1))
    repo.guardar_fragmentos(vieja.id, [("f", _vec(0.02, 300))], "m")

    result = repo.buscar_por_similitud(
        _consulta(), top_k=5, filtros={"fuente": FUENTE, "fecha_desde": date(2026, 1, 1)}
    )

    assert [n.id for n, _ in result] == cumplen[:5]


def test_menos_notas_que_top_k(db_session, make_raw_article, fragmentos_activos):
    repo = NoticiaRepository(db_session)
    ids = []
    for i in range(3):
        n = _nota(db_session, make_raw_article, f"pocas-{i}")
        repo.guardar_fragmentos(n.id, [("a", _vec(0.1 * (i + 1), 1)), ("b", _vec(0.6, 2))], "m")
        ids.append(n.id)

    result = repo.buscar_por_similitud(_consulta(), top_k=10, filtros={"fuente": FUENTE})

    assert [n.id for n, _ in result] == ids


def test_nota_con_muchos_fragmentos_no_tapa_al_resto(db_session, make_raw_article, fragmentos_activos):
    """Aunque una nota llene varias veces el sobre-muestreo, salen `top_k` notas."""
    repo = NoticiaRepository(db_session)
    enorme = _nota(db_session, make_raw_article, "enorme")
    repo.guardar_fragmentos(
        enorme.id, [(f"f{i}", _vec(0.01 + i * 0.00001, (i % 700) + 1)) for i in range(400)], "m"
    )
    resto = []
    for i in range(3):
        n = _nota(db_session, make_raw_article, f"enorme-resto-{i}")
        repo.guardar_fragmentos(n.id, [("f", _vec(0.5 + i * 0.1, 710 + i))], "m")
        resto.append(n.id)

    result = repo.buscar_por_similitud(_consulta(), top_k=4, filtros={"fuente": FUENTE})

    assert [n.id for n, _ in result] == [enorme.id, *resto]


def test_sin_fragmentos_devuelve_vacio(db_session, make_raw_article, fragmentos_activos):
    repo = NoticiaRepository(db_session)
    _nota(db_session, make_raw_article, "sin-frag")

    assert repo.buscar_por_similitud(_consulta(), top_k=5, filtros={"fuente": FUENTE}) == []


def test_flag_desactivado_usa_el_vector_de_la_nota(db_session, make_raw_article):
    assert settings.FRAGMENTOS_ACTIVOS is False
    repo = NoticiaRepository(db_session)
    solo_vector = _nota(db_session, make_raw_article, "flag-vector")
    repo.guardar_embedding(solo_vector.id, _vec(0.1, 1), "m")
    solo_fragmentos = _nota(db_session, make_raw_article, "flag-frag")
    repo.guardar_fragmentos(solo_fragmentos.id, [("f", _vec(0.01, 2))], "m")

    result = repo.buscar_por_similitud(_consulta(), top_k=10, filtros={"fuente": FUENTE})

    assert [n.id for n, _ in result] == [solo_vector.id]
