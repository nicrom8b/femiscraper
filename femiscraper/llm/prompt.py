from __future__ import annotations

from pathlib import Path

_DATA = Path(__file__).resolve().parents[2] / "data"
_PROMPT_PATH = _DATA / "prompt_ufem.md"
_PROMPT_JURISDICCION_PATH = _DATA / "prompt_jurisdiccion.md"


def cargar_prompt() -> str:
    """Lee el prompt UFEM versionado en el repo."""
    if not _PROMPT_PATH.exists():
        raise FileNotFoundError(
            f"Prompt UFEM no encontrado: {_PROMPT_PATH}. Verificá que "
            "`data/prompt_ufem.md` exista (la extracción de la capa 2 lo requiere)."
        )
    return _PROMPT_PATH.read_text(encoding="utf-8")


def cargar_prompt_jurisdiccion() -> str:
    """Lee el prompt corto que solo decide `fuera_de_jujuy`."""
    if not _PROMPT_JURISDICCION_PATH.exists():
        raise FileNotFoundError(
            f"Prompt de jurisdicción no encontrado: {_PROMPT_JURISDICCION_PATH}. "
            "Verificá que `data/prompt_jurisdiccion.md` exista."
        )
    return _PROMPT_JURISDICCION_PATH.read_text(encoding="utf-8")
