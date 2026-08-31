"""Guard: la suite no debe dejar filas escritas en la base.

`tests/conftest.py` usa `settings.DB_URL`, o sea la base que el `.env` tenga
configurada. En el server eso es **produccion**: correr pytest ahi escribe
noticias de prueba en el corpus real. Paso: 3 filas (`https://x.cli/1`,
`/err1`, `/err2`, fuente `test`) quedaron en produccion y el LLM las clasifico
como `femicidio`, inflando el conteo.

El rollback del fixture `db_session` no alcanza porque algunos caminos
commitean por diseno (`extraer_pendientes` es un batch job). Este test corre al
final y falla si quedo basura, sea de donde venga.
"""

from sqlalchemy import func, select

from femiscraper.storage.models import Noticia

# Marcadores que solo puede haber puesto la suite
_FUENTES_DE_TEST = ("test",)
_PREFIJOS_URL_DE_TEST = ("https://x.cli/", "https://a.com/", "https://example.com/")


def test_la_suite_no_dejo_filas_en_la_base(db_session):
    condiciones = [Noticia.fuente.in_(_FUENTES_DE_TEST)]
    for prefijo in _PREFIJOS_URL_DE_TEST:
        condiciones.append(Noticia.url.like(f"{prefijo}%"))

    from sqlalchemy import or_

    filas = list(
        db_session.scalars(select(Noticia).where(or_(*condiciones)).limit(20))
    )
    total = db_session.scalar(
        select(func.count()).select_from(Noticia).where(or_(*condiciones))
    )
    detalle = "\n".join(f"  id={n.id} fuente={n.fuente} url={n.url}" for n in filas)
    assert total == 0, (
        f"La suite dejo {total} fila(s) de prueba en la base "
        f"({db_session.get_bind().url.database}):\n{detalle}\n"
        "Si esta es una base con datos reales, borralas antes de seguir."
    )
