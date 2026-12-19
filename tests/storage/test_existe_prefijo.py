import pytest

from femiscraper.storage.repository import NoticiaRepository


@pytest.mark.integration
def test_existe_prefijo(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    repo.guardar(
        make_raw_article(url="https://www.pregon.com.ar/nota/31399/2026/12/no-habia", fuente="pregon")
    )

    assert repo.existe_prefijo("https://www.pregon.com.ar/nota/31399/")
    assert not repo.existe_prefijo("https://www.pregon.com.ar/nota/3139/")
    assert not repo.existe_prefijo("https://www.pregon.com.ar/nota/31398/")
