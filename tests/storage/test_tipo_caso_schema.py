from femiscraper.storage.models import Noticia


def test_noticia_score_tipo_caso_nullable_default_none(db_session):
    assert hasattr(Noticia, "score_tipo_caso")
    col = Noticia.__table__.c["score_tipo_caso"]
    assert col.nullable is True
    assert col.default is None