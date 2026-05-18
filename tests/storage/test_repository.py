from femiscraper.storage.repository import GuardarResult, NoticiaRepository


def _bulk_insert(db_session, make_raw_article, fuente: str, count: int) -> None:
    repo = NoticiaRepository(db_session)
    for i in range(count):
        repo.guardar(make_raw_article(
            url=f"https://repo-muestrear-test.com/{fuente}/{i}",
            fuente=fuente,
        ))
    db_session.flush()


def test_guardar_nuevo_retorna_guardada(db_session, make_raw_article):
    """SCENARIO-01: artículo nuevo → GUARDADA + defaults correctos."""
    repo = NoticiaRepository(db_session)
    articulo = make_raw_article()

    result, noticia = repo.guardar(articulo)

    assert result == GuardarResult.GUARDADA
    assert noticia is not None
    assert noticia.url == articulo.url
    assert noticia.clasificacion == "sin_clasificar"
    assert noticia.embeddings_ok is False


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
