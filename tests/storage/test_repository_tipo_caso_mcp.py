"""Filtro por tipo_caso, conteo y paginación de listar_por_filtros (exponer-tipo-caso-mcp)."""

from datetime import date

from femiscraper.storage.repository import NoticiaRepository

FUENTE = "mcp_tc_test"


def _crear(
    db_session,
    make_raw_article,
    url: str,
    tipo_caso: str | None,
    fecha: date = date(2022, 6, 1),
    requiere_revision: bool | None = False,
    clasificacion: str = "relevante",
):
    repo = NoticiaRepository(db_session)
    _, noticia = repo.guardar(make_raw_article(url=url, fuente=FUENTE, fecha=fecha))
    noticia.clasificacion = clasificacion
    noticia.tipo_caso = tipo_caso
    noticia.requiere_revision = requiere_revision
    db_session.flush()
    return noticia


def test_listar_filtra_por_tipo_caso(db_session, make_raw_article):
    fem = _crear(db_session, make_raw_article, "https://tc.test/fem", "femicidio")
    _crear(db_session, make_raw_article, "https://tc.test/ctx", "contexto")
    ten = _crear(db_session, make_raw_article, "https://tc.test/ten", "tentativa")
    repo = NoticiaRepository(db_session)

    result = repo.listar_por_filtros(fuente=FUENTE, tipo_caso=["femicidio", "tentativa"])

    assert {n.id for n in result} == {fem.id, ten.id}


def test_listar_tipo_caso_incluye_abstenciones_en_revision(db_session, make_raw_article):
    fem = _crear(db_session, make_raw_article, "https://tc.test/fem", "femicidio")
    duda = _crear(
        db_session, make_raw_article, "https://tc.test/duda", None, requiere_revision=True
    )
    # Sin tipo y sin marca de revisión (nunca pasó por la capa 2): no entra.
    _crear(db_session, make_raw_article, "https://tc.test/pend", None, requiere_revision=None)
    # Rechazo del LLM: no es violencia de género, no entra.
    _crear(
        db_session,
        make_raw_article,
        "https://tc.test/noap",
        "no_aplica",
        requiere_revision=True,
        clasificacion="irrelevante",
    )
    repo = NoticiaRepository(db_session)

    result = repo.listar_por_filtros(fuente=FUENTE, tipo_caso=["femicidio"])

    assert {n.id for n in result} == {fem.id, duda.id}


def test_listar_sin_tipo_caso_no_filtra(db_session, make_raw_article):
    for i, tipo in enumerate(["femicidio", "contexto", None]):
        _crear(db_session, make_raw_article, f"https://tc.test/all-{i}", tipo)
    repo = NoticiaRepository(db_session)

    assert len(repo.listar_por_filtros(fuente=FUENTE)) == 3


def test_contar_por_filtros_ignora_limit(db_session, make_raw_article):
    for i in range(5):
        _crear(db_session, make_raw_article, f"https://tc.test/cnt-{i}", "femicidio")
    _crear(db_session, make_raw_article, "https://tc.test/cnt-ctx", "contexto")
    repo = NoticiaRepository(db_session)

    assert repo.contar_por_filtros(fuente=FUENTE, tipo_caso=["femicidio"]) == 5
    assert repo.contar_por_filtros(fuente=FUENTE) == 6


def test_listar_offset_pagina_sin_repetir_ni_perder(db_session, make_raw_article):
    # Misma fecha en todas: el desempate por id hace estable la paginación.
    creadas = {
        _crear(db_session, make_raw_article, f"https://tc.test/pag-{i}", "femicidio").id
        for i in range(5)
    }
    repo = NoticiaRepository(db_session)

    paginas = [
        repo.listar_por_filtros(fuente=FUENTE, limit=2, offset=offset)
        for offset in (0, 2, 4)
    ]

    ids = [n.id for pagina in paginas for n in pagina]
    assert [len(p) for p in paginas] == [2, 2, 1]
    assert len(ids) == len(set(ids))
    assert set(ids) == creadas


def test_buscar_por_similitud_filtra_por_tipo_caso(db_session, make_raw_article):
    fem = _crear(db_session, make_raw_article, "https://tc.test/sim-fem", "femicidio")
    ctx = _crear(db_session, make_raw_article, "https://tc.test/sim-ctx", "contexto")
    duda = _crear(
        db_session, make_raw_article, "https://tc.test/sim-duda", None, requiere_revision=True
    )
    vec = [1.0] * 768
    repo = NoticiaRepository(db_session)
    for n in (fem, ctx, duda):
        repo.guardar_fragmentos(n.id, [("contenido", vec)], "test-model")

    rows = repo.buscar_por_similitud(
        vec, top_k=10, filtros={"fuente": [FUENTE], "tipo_caso": ["femicidio"]}
    )

    assert {n.id for n, _ in rows} == {fem.id, duda.id}
