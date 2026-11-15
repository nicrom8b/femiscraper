"""Extractor LLM de la capa 2 — `tipo_caso` + campos UFEM en una pasada.

Usa el mismo modelo del sv-chatbot (DeepSeek V4 Flash vía OpenCode Go +
LiteLLM, ver ADR-001 del vault). Una llamada por noticia devuelve un JSON que
se valida con `ResultadoExtraccion` (schema Pydantic).
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from femiscraper.config import settings
from femiscraper.llm.prompt import cargar_prompt, cargar_prompt_jurisdiccion
from femiscraper.llm.schemas import ResultadoExtraccion

TEXTO_AYUDA_KEY = "OPENCODE_GO_API_KEY en .env (o `opencode auth login`)."

# OpenCode Go exige desde el 2026-09-07 que el cliente mande un `x-opencode-session`
# y un User-Agent propio; sin el header rechaza la request con HTTP 400
# (MissingSessionID). Ver https://opencode.ai/docs/go/#where-can-i-use-it
# El session se regenera por request —igual que en el chatbot Siempre Vivas—
# porque con uno fijo el proveedor cachea el prompt.
USER_AGENT = "femiscraper/1.0"


class ExtractorError(Exception):
    """Error de extracción de una noticia individual (no aborta el lote)."""


class ExtractorLLM:
    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        umbral_confianza: float | None = None,
    ) -> None:
        self._model = model or settings.LLM_MODEL
        self._base_url = base_url or settings.LLM_BASE_URL
        self._api_key = api_key
        if self._api_key is None and settings.OPENCODE_GO_API_KEY is not None:
            self._api_key = settings.OPENCODE_GO_API_KEY.get_secret_value()
        if self._api_key is None:
            raise ExtractorError(
                "No hay OPENCODE_GO_API_KEY configurada. "
                f"Configurala en el .env del proyecto ({TEXTO_AYUDA_KEY})"
            )
        self._umbral = (
            umbral_confianza
            if umbral_confianza is not None
            else settings.LLM_UMBRAL_CONFIANZA
        )
        self._prompt = cargar_prompt()

    @staticmethod
    def _headers() -> dict[str, str]:
        """Headers que OpenCode Go exige por request (ver USER_AGENT)."""
        return {
            "x-opencode-session": "fs-" + uuid.uuid4().hex[:24],
            "User-Agent": USER_AGENT,
        }

    def _pedir(self, mensajes: list[dict[str, str]]) -> str:
        from litellm import completion

        resp = completion(
            model=self._model,
            api_key=self._api_key,
            base_url=self._base_url,
            extra_headers=self._headers(),
            messages=mensajes,
            temperature=0.1,
            max_tokens=settings.LLM_MAX_TOKENS,
            timeout=settings.LLM_TIMEOUT,
            num_retries=settings.LLM_NUM_RETRIES,
        )
        choice = resp.choices[0]
        if getattr(choice, "finish_reason", None) == "length":
            raise ExtractorError(
                "El LLM agotó los tokens antes de cerrar el JSON "
                "(respuesta truncada); revisar LLM_MAX_TOKENS."
            )
        contenido = choice.message.content
        if not isinstance(contenido, str):
            raise ExtractorError("El proveedor no devolvió texto.")
        return contenido

    @staticmethod
    def _extraer_json(respuesta: str) -> dict[str, Any]:
        texto = respuesta.strip()
        texto = re.sub(r"^```(?:json)?\s*", "", texto)
        texto = re.sub(r"\s*```$", "", texto)
        try:
            return json.loads(texto)
        except json.JSONDecodeError:
            # fallback: primer bloque {...} en el texto
            inicio = texto.find("{")
            fin = texto.rfind("}")
            if inicio != -1 and fin > inicio:
                try:
                    return json.loads(texto[inicio : fin + 1])
                except json.JSONDecodeError:
                    pass
            raise ExtractorError("El LLM no devolvió JSON válido.")

    def extraer(self, titulo: str, contenido: str) -> ResultadoExtraccion:
        """Clasifica y extrae UFEM de una noticia en una sola llamada."""
        usuario = f"Título: {titulo}\n\nContenido:\n{contenido}"
        try:
            respuesta = self._pedir(
                [
                    {"role": "system", "content": self._prompt},
                    {"role": "user", "content": usuario},
                ]
            )
        except ExtractorError:
            raise
        except Exception as exc:  # noqa: BLE001 - error del proveedor
            raise ExtractorError(f"Fallo la llamada al LLM: {exc}") from exc

        datos = self._extraer_json(respuesta)
        try:
            resultado = ResultadoExtraccion.model_validate(datos)
        except Exception as exc:  # noqa: BLE001
            raise ExtractorError(f"Salida fuera de schema: {exc}") from exc

        # Abstención: confianza bajo umbral → no asignar tipo_caso
        if resultado.confianza < self._umbral:
            resultado.tipo_caso = None
            resultado.requiere_revision = True
        return resultado

    def ubicar(self, titulo: str, contenido: str) -> bool | None:
        """Decide solo la jurisdicción de una nota ya tipificada.

        Devuelve True si el hecho ocurrió fuera de Jujuy, False si ocurrió en
        Jujuy y None si el texto no permite determinarlo. Usa un prompt corto:
        no reclasifica ni extrae campos UFEM.
        """
        usuario = f"Título: {titulo}\n\nContenido:\n{contenido}"
        try:
            respuesta = self._pedir(
                [
                    {"role": "system", "content": cargar_prompt_jurisdiccion()},
                    {"role": "user", "content": usuario},
                ]
            )
        except ExtractorError:
            raise
        except Exception as exc:  # noqa: BLE001 - error del proveedor
            raise ExtractorError(f"Fallo la llamada al LLM: {exc}") from exc

        datos = self._extraer_json(respuesta)
        if not isinstance(datos, dict) or "fuera_de_jujuy" not in datos:
            raise ExtractorError("La respuesta no trae `fuera_de_jujuy`.")
        valor = datos["fuera_de_jujuy"]
        if valor is not None and not isinstance(valor, bool):
            raise ExtractorError(f"`fuera_de_jujuy` fuera de schema: {valor!r}")
        return valor

    def extraer_batch(
        self, noticias: list[tuple[int, str, str]]
    ) -> list[tuple[int, ResultadoExtraccion | None, str | None]]:
        """Lote: (id, resultado, error) — una noticia fallida no aborta el resto."""
        resultados: list[tuple[int, ResultadoExtraccion | None, str | None]] = []
        for id_, titulo, contenido in noticias:
            try:
                resultados.append((id_, self.extraer(titulo, contenido), None))
            except ExtractorError as exc:
                resultados.append((id_, None, str(exc)))
        return resultados