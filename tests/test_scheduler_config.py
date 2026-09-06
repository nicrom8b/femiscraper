"""Guard: el crontab del scheduler tiene que quedar propiedad de root.

BusyBox `crond` ignora **en silencio** cualquier crontab de `/etc/crontabs/`
cuyo dueno no sea el usuario que nombra el archivo (`root` -> uid 0). Un
bind-mount de `./scripts/crontab` trae el uid del host (1000), asi que crond
levantaba, despertaba cada 60s y no cargaba nada: la ingesta programada nunca
corrio entre el 2026-08-08 y el 2026-09-06.

Aislado experimentalmente en el server (misma imagen, unica variable el dueno):

| crontab montado          | dueno    | modo | ejecuta |
|--------------------------|----------|------|---------|
| bind-mount del host      | uid 1000 | 664  | NO      |
| bind-mount creado por root | root   | 600  | si      |
| bind-mount creado por root | root   | 664  | si      |

El fallo es silencioso por partida doble: crond no lo reporta, y `-l` mandaba
sus logs a syslog, que en el contenedor no existe. Por eso el guard cubre las
tres condiciones: staging path, re-owning a root, y logs a stderr.

Ver `docs/postmortem-scheduler-crond.md`.
"""

from pathlib import Path

import pytest
import yaml

COMPOSE = Path(__file__).resolve().parents[1] / "docker-compose.yml"
CRONTAB_DE_CROND = "/etc/crontabs/root"


@pytest.fixture(scope="module")
def scheduler() -> dict:
    compose = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    servicio = compose["services"].get("scheduler")
    assert servicio is not None, "docker-compose.yml no define el servicio 'scheduler'"
    return servicio


def test_el_crontab_no_se_monta_directo_sobre_el_de_crond(scheduler):
    """Un bind-mount trae el uid del host y crond descarta el archivo."""
    montajes = [str(v) for v in scheduler.get("volumes", [])]
    directos = [v for v in montajes if v.split(":")[1:2] == [CRONTAB_DE_CROND]]
    assert not directos, (
        f"El scheduler monta {directos} directamente sobre {CRONTAB_DE_CROND}. "
        "El archivo llega con el uid del host (1000) y BusyBox crond lo ignora "
        "en silencio. Monta a un path de staging y copialo a root en el arranque."
    )


def test_el_comando_reasigna_el_crontab_a_root(scheduler):
    """El arranque tiene que dejar el crontab como root antes de exec crond."""
    comando = " ".join(str(c) for c in scheduler.get("command", []))
    assert "chown root" in comando and CRONTAB_DE_CROND in comando, (
        "El command del scheduler debe copiar el crontab a "
        f"{CRONTAB_DE_CROND} y hacerle chown a root antes de arrancar crond. "
        f"Command actual: {comando!r}"
    )


def test_crond_loguea_a_stderr_y_no_a_syslog(scheduler):
    """`-l` manda a syslog, que no existe en el contenedor: el fallo fue invisible."""
    comando = [str(c) for c in scheduler.get("command", [])]
    texto = " ".join(comando)
    assert "crond" in texto, f"El scheduler no arranca crond: {texto!r}"
    assert " -d " in f" {texto} ", (
        "crond tiene que correr con -d (log a stderr, visible en `docker logs`). "
        f"Con -l los logs van a syslog y en el contenedor se pierden. Command: {texto!r}"
    )
