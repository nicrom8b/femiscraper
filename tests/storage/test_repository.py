from femiscraper.storage.repository import GuardarResult, NoticiaRepository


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
