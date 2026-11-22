from datetime import date

from femiscraper.storage.repository import NoticiaRepository


def test_dias_con_notas_por_fuente(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    for i in range(3):
        repo.guardar(make_raw_article(url=f"https://dias.test/{i}", fuente="fuente-dias-test"))
    db_session.flush()

    dias = repo.dias_con_notas_por_fuente(desde=date(2000, 1, 1))

    assert len(dias["fuente-dias-test"]) == 1  # las tres guardadas hoy: un solo día
    assert dias["fuente-dias-test"] == sorted(dias["fuente-dias-test"])
