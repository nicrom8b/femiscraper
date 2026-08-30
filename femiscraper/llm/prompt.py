from __future__ import annotations

from pathlib import Path

_PROMPT_PATH = Path(__file__).resolve().parents[2] / "data" / "prompt_ufem.md"


def cargar_prompt() -> str:
    """Lee el prompt UFEM versionado en el repo."""
    if not _PROMPT_PATH.exists():
        raise FileNotFoundError(
            f"Prompt UFEM no encontrado: {_PROMPT_PATH}. Verificá que "
            "`data/prompt_ufem.md` exista (la extracción de la capa 2 lo requiere)."
        )
    return _PROMPT_PATH.read_text(encoding="utf-8")