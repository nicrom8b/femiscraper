"""Guard: la imagen `serve` tiene que llevar los assets que el runtime lee.

`femiscraper/llm/prompt.py` carga el prompt de la capa 2 desde `data/prompt_ufem.md`,
un path RELATIVO A LA RAIZ DEL REPO, no un recurso del paquete. El Dockerfile copiaba
`femiscraper/`, `alembic/` y `models/` pero no `data/`, asi que dentro del contenedor el
archivo no existia.

No se noto porque la capa 2 siempre se habia corrido desde el `.venv` del host, donde
`data/` esta ahi nomas. La primera ingesta automatica real (2026-09-06) fallo con:

    FileNotFoundError: Prompt UFEM no encontrado: /app/data/prompt_ufem.md

Los stages anteriores (scrape, classify, embed) habian terminado bien: el pipeline
recupero 463 noticias y murio recien en el ultimo paso.

Ver `docs/postmortem-scheduler-crond.md` §8.
"""

import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
DOCKERFILE = RAIZ / "Dockerfile"

# Assets fuera del paquete que el runtime de la imagen `serve` lee en disco
ASSETS_DE_RUNTIME = ("data/prompt_ufem.md", "data/prompt_jurisdiccion.md")


def _stage(nombre: str) -> str:
    """Devuelve el texto del stage pedido, hasta el proximo FROM."""
    texto = DOCKERFILE.read_text(encoding="utf-8")
    bloques = re.split(r"^FROM ", texto, flags=re.MULTILINE)
    for bloque in bloques:
        if re.match(rf"\S+\s+AS\s+{re.escape(nombre)}\b", bloque):
            return bloque
    raise AssertionError(f"El Dockerfile no define el stage {nombre!r}")


@pytest.mark.parametrize("asset", ASSETS_DE_RUNTIME)
def test_el_asset_existe_en_el_repo(asset):
    assert (RAIZ / asset).is_file(), f"Falta {asset} en el repo"


@pytest.mark.parametrize("asset", ASSETS_DE_RUNTIME)
def test_la_imagen_serve_copia_el_asset(asset):
    """`serve` corre embed/search/mcp-serve/ingest: necesita los assets en disco."""
    serve = _stage("serve")
    copiado = any(
        linea.startswith("COPY ") and asset.split("/")[0] in linea
        for linea in serve.splitlines()
    )
    assert copiado, (
        f"El stage 'serve' del Dockerfile no copia {asset!r}. "
        "El runtime lo lee por path relativo a la raiz del repo, no como recurso del "
        "paquete: sin el COPY, la capa 2 muere con FileNotFoundError dentro del contenedor."
    )


@pytest.mark.parametrize("asset", ASSETS_DE_RUNTIME)
def test_el_asset_no_esta_excluido_por_dockerignore(asset):
    ignorados = {
        linea.strip()
        for linea in (RAIZ / ".dockerignore").read_text(encoding="utf-8").splitlines()
        if linea.strip() and not linea.startswith("#")
    }
    for parte in (asset, asset.split("/")[0]):
        assert parte not in ignorados, (
            f"{parte!r} esta en .dockerignore: el COPY del Dockerfile no lo va a incluir."
        )
