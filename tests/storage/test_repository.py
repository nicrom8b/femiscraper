from datetime import date

import pytest

from femiscraper.config import settings
from femiscraper.storage.repository import GuardarResult, NoticiaRepository


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _bulk_insert(db_session, make_raw_article, fuente: str, count: int) -> None:
    repo = NoticiaRepository(db_session)
    for i in range(count):
        repo.guardar(make_raw_article(
            url=f"https://repo-muestrear-test.com/{fuente}/{i}",
            fuente=fuente,
        ))
    db_session.flush()


def _unit_vec(dim: int, idx: int = 0) -> list[float]:
    """Vector unitario con 1.0 en la posición idx y 0.0 en el resto."""
    v = [0.0] * dim
    v[idx % dim] = 1.0
    return v


def _insert_with_clasificacion(db_session, make_raw_article, url_prefix: str, clasificacion: str, count: int, fecha: date | None = None) -> list:
    repo = NoticiaRepository(db_session)
    noticias = []
    for i in range(count):
        _, n = repo.guardar(make_raw_article(
            url=f"https://clasificacion-test.com/{url_prefix}/{i}",
            fuente="test_clasi",
            fecha=fecha or date(2025, 3, 15),
        ))
        if n:
            n.clasificacion = clasificacion
            db_session.flush()
            noticias.append(n)
    return noticias


# ---------------------------------------------------------------------------
# Tests básicos de guardar / existe
# ---------------------------------------------------------------------------

def test_guardar_nuevo_retorna_guardada(db_session, make_raw_article):
    """SCENARIO-01: artículo nuevo → GUARDADA + defaults correctos."""
    repo = NoticiaRepository(db_session)
    articulo = make_raw_article()

    result, noticia = repo.guardar(articulo)

    assert result == GuardarResult.GUARDADA
    assert noticia is not None
    assert noticia.url == articulo.url
    assert noticia.clasificacion == "sin_clasificar"
    assert noticia.embedding is None


def test_guardar_duplicado_retorna_duplicada(db_session, make_raw_article):
    """SCENARIO-02: misma URL → DUPLICADA sin incrementar conteo."""
    repo = NoticiaRepository(db_session)
    articulo = make_raw_article(url="https://example.com/duplicado")

    result1, _ = repo.guardar(articulo)
    result2, noticia2 = repo.guardar(articulo)

    assert result1 == GuardarResult.GUARDADA
    assert result2 == GuardarResult.DUPLICADA
    assert noticia2 is None


def test_existe_url_guardada(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    articulo = make_raw_article(url="https://example.com/existe-test")

    assert repo.existe(articulo.url) is False
    repo.guardar(articulo)
    assert repo.existe(articulo.url) is True


def test_existe_url_nueva_retorna_false(db_session):
    repo = NoticiaRepository(db_session)
    assert repo.existe("https://example.com/nunca-guardada") is False


def test_guardar_multiples_articulos_mismo_hecho(db_session, make_raw_article):
    """SCENARIO-03: dos URLs distintas del mismo hecho → ambas persisten."""
    repo = NoticiaRepository(db_session)
    a1 = make_raw_article(url="https://example.com/hecho-url-1")
    a2 = make_raw_article(url="https://example.com/hecho-url-2")

    r1, n1 = repo.guardar(a1)
    r2, n2 = repo.guardar(a2)

    assert r1 == GuardarResult.GUARDADA
    assert r2 == GuardarResult.GUARDADA
    assert n1.id != n2.id


# ---------------------------------------------------------------------------
# Tests de muestreo / conteo
# ---------------------------------------------------------------------------

def test_contar_por_fuente_con_articulos(db_session, make_raw_article):
    _bulk_insert(db_session, make_raw_article, "contar_fuente_a", 7)
    repo = NoticiaRepository(db_session)
    assert repo.contar_por_fuente("contar_fuente_a") == 7


def test_contar_por_fuente_sin_articulos(db_session):
    repo = NoticiaRepository(db_session)
    assert repo.contar_por_fuente("fuente_sin_articulos_xyz") == 0


def test_muestrear_fuente_exactly_n(db_session, make_raw_article):
    _bulk_insert(db_session, make_raw_article, "muestrear_exacta", 30)
    repo = NoticiaRepository(db_session)
    result = repo.muestrear_fuente("muestrear_exacta", 10, 42)
    assert len(result) == 10
    assert all(n.fuente == "muestrear_exacta" for n in result)


def test_muestrear_fuente_less_than_n(db_session, make_raw_article):
    _bulk_insert(db_session, make_raw_article, "muestrear_poco", 5)
    repo = NoticiaRepository(db_session)
    result = repo.muestrear_fuente("muestrear_poco", 10, 42)
    assert len(result) == 5


def test_muestrear_fuente_empty(db_session):
    repo = NoticiaRepository(db_session)
    result = repo.muestrear_fuente("fuente_sin_datos", 10, 42)
    assert result == []


def test_muestrear_fuente_reproducible(db_session, make_raw_article):
    _bulk_insert(db_session, make_raw_article, "muestrear_repro", 30)
    repo = NoticiaRepository(db_session)
    ids_1 = sorted(n.id for n in repo.muestrear_fuente("muestrear_repro", 10, 42))
    ids_2 = sorted(n.id for n in repo.muestrear_fuente("muestrear_repro", 10, 42))
    assert ids_1 == ids_2


# ---------------------------------------------------------------------------
# Tests F4: pendientes_de_embedding
# ---------------------------------------------------------------------------

def test_pendientes_default_excluye_irrelevantes_y_sin_clasificar(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    fem = _insert_with_clasificacion(db_session, make_raw_article, "pend-fem", "relevante", 3)
    _insert_with_clasificacion(db_session, make_raw_article, "pend-irr", "irrelevante", 2)
    _insert_with_clasificacion(db_session, make_raw_article, "pend-sc", "sin_clasificar", 2)

    result = list(repo.pendientes_de_embedding())

    ids = {n.id for n in result}
    assert {n.id for n in fem}.issubset(ids)
    for n in result:
        assert n.clasificacion == "relevante"


def test_pendientes_include_unclassified_agrega_sin_clasificar(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    fem = _insert_with_clasificacion(db_session, make_raw_article, "pend2-fem", "relevante", 2)
    sc = _insert_with_clasificacion(db_session, make_raw_article, "pend2-sc", "sin_clasificar", 2)
    _insert_with_clasificacion(db_session, make_raw_article, "pend2-irr", "irrelevante", 2)

    result = list(repo.pendientes_de_embedding(include_unclassified=True))

    ids = {n.id for n in result}
    assert {n.id for n in fem}.issubset(ids)
    assert {n.id for n in sc}.issubset(ids)
    for n in result:
        assert n.clasificacion != "irrelevante"


def test_pendientes_excluye_noticias_con_embedding(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    noticias = _insert_with_clasificacion(db_session, make_raw_article, "pend3-fem", "relevante", 3)
    # Guardar embedding solo en la primera
    vec = _unit_vec(settings.EMBEDDING_DIM)
    repo.guardar_embedding(noticias[0].id, vec, "test-model")

    result = list(repo.pendientes_de_embedding())

    ids = {n.id for n in result}
    assert noticias[0].id not in ids
    assert noticias[1].id in ids
    assert noticias[2].id in ids


def test_pendientes_orden_fecha_desc(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    _insert_with_clasificacion(db_session, make_raw_article, "pend4-a", "relevante", 1, fecha=date(2025, 1, 1))
    _insert_with_clasificacion(db_session, make_raw_article, "pend4-b", "relevante", 1, fecha=date(2025, 6, 1))
    _insert_with_clasificacion(db_session, make_raw_article, "pend4-c", "relevante", 1, fecha=date(2025, 12, 1))

    fechas = [n.fecha for n in repo.pendientes_de_embedding()]

    for i in range(len(fechas) - 1):
        assert fechas[i] >= fechas[i + 1]


# ---------------------------------------------------------------------------
# Tests F4: guardar_embedding
# ---------------------------------------------------------------------------

def test_guardar_embedding_persiste_vector_modelo_y_timestamp(db_session, make_raw_article):
    from datetime import datetime, timezone

    repo = NoticiaRepository(db_session)
    _, noticia = repo.guardar(make_raw_article(url="https://emb-test.com/1"))
    noticia.clasificacion = "relevante"
    db_session.flush()

    vec = _unit_vec(settings.EMBEDDING_DIM)
    t_antes = datetime.now(timezone.utc)
    repo.guardar_embedding(noticia.id, vec, "intfloat/multilingual-e5-base")
    db_session.refresh(noticia)

    assert noticia.embedding is not None
    assert len(noticia.embedding) == settings.EMBEDDING_DIM
    assert noticia.embedding_model == "intfloat/multilingual-e5-base"
    assert noticia.embedding_at is not None
    assert noticia.embedding_at >= t_antes


def test_guardar_embedding_sobrescribe_existente_actualiza_audit(db_session, make_raw_article):
    import time

    repo = NoticiaRepository(db_session)
    _, noticia = repo.guardar(make_raw_article(url="https://emb-test.com/2"))
    noticia.clasificacion = "relevante"
    db_session.flush()

    vec_a = _unit_vec(settings.EMBEDDING_DIM, 0)
    repo.guardar_embedding(noticia.id, vec_a, "modelo_A")
    db_session.refresh(noticia)
    t1 = noticia.embedding_at

    time.sleep(0.01)
    vec_b = _unit_vec(settings.EMBEDDING_DIM, 1)
    repo.guardar_embedding(noticia.id, vec_b, "modelo_B")
    db_session.refresh(noticia)

    assert noticia.embedding_model == "modelo_B"
    assert noticia.embedding_at > t1


def test_guardar_embedding_dim_mismatch_levanta_error(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    _, noticia = repo.guardar(make_raw_article(url="https://emb-test.com/3"))

    vec_malo = [0.1] * (settings.EMBEDDING_DIM + 1)
    with pytest.raises(ValueError, match="dim mismatch"):
        repo.guardar_embedding(noticia.id, vec_malo, "modelo")


# ---------------------------------------------------------------------------
# Tests F4: buscar_por_similitud
# ---------------------------------------------------------------------------

def _insert_with_embedding(db_session, make_raw_article, url: str, clasificacion: str, vec: list[float], fecha: date | None = None) -> object:
    repo = NoticiaRepository(db_session)
    _, noticia = repo.guardar(make_raw_article(url=url, fecha=fecha or date(2025, 6, 1)))
    if noticia:
        noticia.clasificacion = clasificacion
        db_session.flush()
        repo.guardar_embedding(noticia.id, vec, "test-model")
        db_session.refresh(noticia)
    return noticia


def test_buscar_por_similitud_retorna_top_k_ordenado(db_session, make_raw_article):
    dim = settings.EMBEDDING_DIM
    for i in range(5):
        _insert_with_embedding(
            db_session, make_raw_article,
            f"https://sim-test.com/top-k/{i}",
            "relevante",
            _unit_vec(dim, i),
        )

    repo = NoticiaRepository(db_session)
    query = _unit_vec(dim, 0)
    result = repo.buscar_por_similitud(query, top_k=3)

    assert len(result) == 3
    distancias = [d for _, d in result]
    assert distancias == sorted(distancias)


def test_buscar_por_similitud_filtro_clasificacion(db_session, make_raw_article):
    dim = settings.EMBEDDING_DIM
    _insert_with_embedding(db_session, make_raw_article, "https://sim-test.com/fc-fem", "relevante", _unit_vec(dim, 10))
    _insert_with_embedding(db_session, make_raw_article, "https://sim-test.com/fc-irr", "irrelevante", _unit_vec(dim, 11))

    repo = NoticiaRepository(db_session)
    result = repo.buscar_por_similitud(_unit_vec(dim, 0), top_k=10, filtros={"clasificacion": "relevante"})

    assert all(n.clasificacion == "relevante" for n, _ in result)


def test_buscar_por_similitud_filtro_rango_fechas(db_session, make_raw_article):
    dim = settings.EMBEDDING_DIM
    _insert_with_embedding(db_session, make_raw_article, "https://sim-test.com/fr-dentro", "relevante", _unit_vec(dim, 20), fecha=date(2025, 9, 1))
    _insert_with_embedding(db_session, make_raw_article, "https://sim-test.com/fr-fuera", "relevante", _unit_vec(dim, 21), fecha=date(2024, 1, 1))

    repo = NoticiaRepository(db_session)
    result = repo.buscar_por_similitud(
        _unit_vec(dim, 0), top_k=10,
        filtros={"fecha_desde": date(2025, 1, 1), "fecha_hasta": date(2025, 12, 31)},
    )

    for n, _ in result:
        assert date(2025, 1, 1) <= n.fecha <= date(2025, 12, 31)


def test_buscar_por_similitud_excluye_sin_embedding(db_session, make_raw_article):
    dim = settings.EMBEDDING_DIM
    # Con embedding
    _insert_with_embedding(db_session, make_raw_article, "https://sim-test.com/se-con", "relevante", _unit_vec(dim, 30))
    # Sin embedding
    repo = NoticiaRepository(db_session)
    _, sin_emb = repo.guardar(make_raw_article(url="https://sim-test.com/se-sin"))
    if sin_emb:
        sin_emb.clasificacion = "relevante"
        db_session.flush()

    result = repo.buscar_por_similitud(_unit_vec(dim, 0), top_k=50)

    assert all(n.embedding is not None for n, _ in result)


def test_buscar_por_similitud_top_k_mayor_que_universo(db_session, make_raw_article):
    dim = settings.EMBEDDING_DIM
    for i in range(3):
        _insert_with_embedding(db_session, make_raw_article, f"https://sim-test.com/tk/{i}", "relevante", _unit_vec(dim, 40 + i))

    repo = NoticiaRepository(db_session)
    result = repo.buscar_por_similitud(_unit_vec(dim, 0), top_k=100)

    assert len(result) <= 100


def test_buscar_por_similitud_filtro_clasificacion_lista(db_session, make_raw_article):
    dim = settings.EMBEDDING_DIM
    _insert_with_embedding(db_session, make_raw_article, "https://sim-test.com/lista-fem", "relevante", _unit_vec(dim, 50))
    _insert_with_embedding(db_session, make_raw_article, "https://sim-test.com/lista-ten", "relevante", _unit_vec(dim, 51))
    _insert_with_embedding(db_session, make_raw_article, "https://sim-test.com/lista-irr", "irrelevante", _unit_vec(dim, 52))

    repo = NoticiaRepository(db_session)
    result = repo.buscar_por_similitud(
        _unit_vec(dim, 0), top_k=10, filtros={"clasificacion": ["relevante"]}
    )

    assert len(result) >= 2
    assert all(n.clasificacion == "relevante" for n, _ in result)


def test_buscar_por_similitud_filtro_fuente_lista(db_session, make_raw_article):
    dim = settings.EMBEDDING_DIM
    repo = NoticiaRepository(db_session)
    _, n1 = repo.guardar(make_raw_article(url="https://sim-test.com/fuente-tod", fuente="todojujuy"))
    if n1:
        n1.clasificacion = "relevante"
        db_session.flush()
        repo.guardar_embedding(n1.id, _unit_vec(dim, 60), "test-model")

    _, n2 = repo.guardar(make_raw_article(url="https://sim-test.com/fuente-pre", fuente="pregon"))
    if n2:
        n2.clasificacion = "relevante"
        db_session.flush()
        repo.guardar_embedding(n2.id, _unit_vec(dim, 61), "test-model")

    _, n3 = repo.guardar(make_raw_article(url="https://sim-test.com/fuente-otro", fuente="eltribuno"))
    if n3:
        n3.clasificacion = "relevante"
        db_session.flush()
        repo.guardar_embedding(n3.id, _unit_vec(dim, 62), "test-model")

    result = repo.buscar_por_similitud(
        _unit_vec(dim, 0), top_k=10, filtros={"fuente": ["todojujuy", "pregon"]}
    )

    assert len(result) >= 2
    assert all(n.fuente in ("todojujuy", "pregon") for n, _ in result)


# ---------------------------------------------------------------------------
# Tests F6: consultas para MCP
# ---------------------------------------------------------------------------

def test_obtener_por_id_existente(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    _, noticia = repo.guardar(make_raw_article(url="https://mcp-test.com/por-id"))

    result = repo.obtener_por_id(noticia.id)

    assert result is not None
    assert result.id == noticia.id
    assert result.url == "https://mcp-test.com/por-id"


def test_obtener_por_id_inexistente(db_session):
    repo = NoticiaRepository(db_session)

    assert repo.obtener_por_id(999999) is None


def _insert_for_mcp(
    db_session,
    make_raw_article,
    url: str,
    fuente: str,
    clasificacion: str,
    fecha: date,
    departamento: str | None = None,
):
    repo = NoticiaRepository(db_session)
    _, noticia = repo.guardar(
        make_raw_article(url=url, fuente=fuente, fecha=fecha)
    )
    noticia.clasificacion = clasificacion
    noticia.departamento = departamento
    db_session.flush()
    return noticia


def test_agregados_sin_rango(db_session, make_raw_article):
    _insert_for_mcp(
        db_session,
        make_raw_article,
        "https://mcp-test.com/ag-1",
        "mcp_ag_desde_fuera",
        "relevante",
        date(2025, 1, 1),
        "San Pedro",
    )
    _insert_for_mcp(
        db_session,
        make_raw_article,
        "https://mcp-test.com/ag-2",
        "pregon",
        "irrelevante",
        date(2025, 2, 1),
        "San Salvador",
    )
    repo = NoticiaRepository(db_session)

    result = repo.agregados()

    assert result["total"] >= 2
    assert result["por_clasificacion"]["relevante"] >= 1
    assert result["por_clasificacion"]["irrelevante"] >= 1
    assert result["por_fuente"]["pregon"] >= 1
    assert result["por_departamento"]["San Pedro"] >= 1


def test_agregados_con_fecha_desde(db_session, make_raw_article):
    _insert_for_mcp(
        db_session,
        make_raw_article,
        "https://mcp-test.com/ag-desde-fuera",
        "pregon",
        "relevante",
        date(2024, 12, 31),
    )
    _insert_for_mcp(
        db_session,
        make_raw_article,
        "https://mcp-test.com/ag-desde-dentro",
        "mcp_ag_desde_dentro",
        "relevante",
        date(2025, 1, 1),
    )
    repo = NoticiaRepository(db_session)

    result = repo.agregados(fecha_desde=date(2025, 1, 1))

    assert result["por_fuente"].get("mcp_ag_desde_dentro", 0) == 1
    assert result["por_fuente"].get("mcp_ag_desde_fuera", 0) == 0


def test_agregados_con_rango_completo(db_session, make_raw_article):
    _insert_for_mcp(
        db_session,
        make_raw_article,
        "https://mcp-test.com/ag-rango-dentro",
        "mcp_ag_rango_dentro",
        "relevante",
        date(2025, 6, 1),
    )
    _insert_for_mcp(
        db_session,
        make_raw_article,
        "https://mcp-test.com/ag-rango-fuera",
        "mcp_ag_rango_fuera",
        "relevante",
        date(2026, 1, 1),
    )
    repo = NoticiaRepository(db_session)

    result = repo.agregados(
        fecha_desde=date(2025, 1, 1), fecha_hasta=date(2025, 12, 31)
    )

    assert result["por_fuente"].get("mcp_ag_rango_dentro", 0) == 1
    assert result["por_fuente"].get("mcp_ag_rango_fuera", 0) == 0


def test_agregados_corpus_vacio(db_session):
    repo = NoticiaRepository(db_session)

    result = repo.agregados(
        fecha_desde=date(2030, 1, 1), fecha_hasta=date(2030, 12, 31)
    )

    assert result == {
        "total": 0,
        "por_jurisdiccion": {"fuera_de_jujuy": 0, "en_jujuy": 0, "sin_determinar": 0},
        "por_clasificacion": {},
        "por_fuente": {},
        "por_departamento": {},
    }


def test_listar_por_filtros_fuente(db_session, make_raw_article):
    _insert_for_mcp(
        db_session,
        make_raw_article,
        "https://mcp-test.com/list-fuente-1",
        "pregon",
        "relevante",
        date(2025, 1, 1),
    )
    _insert_for_mcp(
        db_session,
        make_raw_article,
        "https://mcp-test.com/list-fuente-2",
        "todojujuy",
        "relevante",
        date(2025, 1, 1),
    )
    repo = NoticiaRepository(db_session)

    result = repo.listar_por_filtros(fuente="pregon")

    assert result
    assert all(n.fuente == "pregon" for n in result)


def test_listar_por_filtros_combinado(db_session, make_raw_article):
    _insert_for_mcp(
        db_session,
        make_raw_article,
        "https://mcp-test.com/list-combo-ok",
        "todojujuy",
        "relevante",
        date(2025, 6, 1),
    )
    _insert_for_mcp(
        db_session,
        make_raw_article,
        "https://mcp-test.com/list-combo-fuente",
        "pregon",
        "relevante",
        date(2025, 6, 1),
    )
    repo = NoticiaRepository(db_session)

    result = repo.listar_por_filtros(
        fuente="todojujuy",
        clasificacion=["relevante"],
        fecha_desde=date(2025, 1, 1),
    )

    assert result
    assert all(n.fuente == "todojujuy" for n in result)
    assert all(n.clasificacion == "relevante" for n in result)
    assert all(n.fecha >= date(2025, 1, 1) for n in result)


def test_listar_por_filtros_limit_aplicado(db_session, make_raw_article):
    for i in range(5):
        _insert_for_mcp(
            db_session,
            make_raw_article,
            f"https://mcp-test.com/list-limit-{i}",
            "pregon",
            "relevante",
            date(2025, 1, 1),
        )
    repo = NoticiaRepository(db_session)

    result = repo.listar_por_filtros(fuente="pregon", limit=2)

    assert len(result) == 2


def test_listar_por_filtros_orden_fecha_desc(db_session, make_raw_article):
    _insert_for_mcp(
        db_session,
        make_raw_article,
        "https://mcp-test.com/list-order-old",
        "pregon",
        "relevante",
        date(2025, 1, 1),
    )
    _insert_for_mcp(
        db_session,
        make_raw_article,
        "https://mcp-test.com/list-order-new",
        "pregon",
        "relevante",
        date(2025, 12, 1),
    )
    repo = NoticiaRepository(db_session)

    result = repo.listar_por_filtros(fuente="pregon", limit=10)
    fechas = [n.fecha for n in result]

    assert fechas == sorted(fechas, reverse=True)


def test_buscar_texto_sin_limit_devuelve_todos(db_session, make_raw_article):
    for i in range(3):
        repo = NoticiaRepository(db_session)
        repo.guardar(
            make_raw_article(
                url=f"https://mcp-test.com/text-all-{i}",
                titulo=f"Caso Belgrano {i}",
            )
        )
    repo = NoticiaRepository(db_session)

    result = repo.buscar_texto("Belgrano")

    assert len(result) >= 3


def test_buscar_texto_con_limit_acota_resultado(db_session, make_raw_article):
    for i in range(3):
        repo = NoticiaRepository(db_session)
        repo.guardar(
            make_raw_article(
                url=f"https://mcp-test.com/text-limit-{i}",
                titulo=f"Caso Humahuaca {i}",
            )
        )
    repo = NoticiaRepository(db_session)

    result = repo.buscar_texto("Humahuaca", limit=2)

    assert len(result) == 2
