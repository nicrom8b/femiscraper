"""Guard: los servicios que corren adentro de Docker no pueden apuntar a localhost.

`DB_URL` en `.env` es la URL **del host** (`@localhost:5432`), porque Postgres
publica el puerto en `127.0.0.1`. Adentro de un contenedor, `localhost` es el
propio contenedor: la conexion muere con "connection refused".

El commit 65df715 (2026-08-30) saco la URL fija `@postgres:5432` de los
servicios y la reemplazo por `${DB_URL}` para no hardcodear la password. La
password dejo de estar hardcodeada, pero los contenedores pasaron a apuntar al
host equivocado.

Quedo latente: `femiscraper-mcp` seguia funcionando solo porque su contenedor se
habia creado ANTES del cambio y conservaba el valor viejo en memoria. El primer
`ingest-job` que corrio despues (2026-09-06) fallo al instante, y un
`docker compose up -d femiscraper-mcp` habria cortado el acceso del chatbot al
corpus.

La password sigue viniendo de `.env`; lo unico que se fija en el compose es el
**host**, que es topologia de la red de Docker, no un secreto.
"""

from pathlib import Path

import pytest
import yaml

COMPOSE = Path(__file__).resolve().parents[1] / "docker-compose.yml"

# Servicios que ejecutan codigo de femiscraper contra Postgres desde adentro de la red
SERVICIOS_CON_DB = ("app", "femiscraper-mcp", "ingest-job")
HOSTS_DEL_HOST = ("localhost", "127.0.0.1")


@pytest.fixture(scope="module")
def servicios() -> dict:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]


@pytest.mark.parametrize("nombre", SERVICIOS_CON_DB)
def test_el_servicio_apunta_a_postgres_y_no_al_host(servicios, nombre):
    servicio = servicios.get(nombre)
    assert servicio is not None, f"docker-compose.yml no define el servicio {nombre!r}"

    db_url = (servicio.get("environment") or {}).get("DB_URL")
    assert db_url is not None, (
        f"{nombre} no fija DB_URL, asi que hereda la del .env por env_file. "
        "Esa URL apunta a localhost y adentro del contenedor no resuelve a Postgres."
    )

    assert "${DB_URL}" not in db_url, (
        f"{nombre} delega DB_URL al .env del host (valor: {db_url!r}). "
        "El .env tiene la URL del host (@localhost); el contenedor necesita @postgres."
    )

    for host in HOSTS_DEL_HOST:
        assert host not in db_url, (
            f"{nombre} apunta a {host!r} en DB_URL ({db_url!r}). "
            "Adentro del contenedor eso es el propio contenedor, no Postgres."
        )

    assert "@postgres:" in db_url, (
        f"{nombre} deberia conectarse al servicio 'postgres' de la red de compose. "
        f"DB_URL actual: {db_url!r}"
    )


@pytest.mark.parametrize("nombre", SERVICIOS_CON_DB)
def test_la_password_sigue_viniendo_del_env(servicios, nombre):
    """Fijar el host no puede reintroducir la password hardcodeada (ver 65df715)."""
    db_url = (servicios[nombre].get("environment") or {}).get("DB_URL", "")
    assert "${POSTGRES_PASSWORD}" in db_url, (
        f"{nombre} tiene que tomar la password de .env via ${{POSTGRES_PASSWORD}}, "
        f"no hardcodearla. DB_URL actual: {db_url!r}"
    )
