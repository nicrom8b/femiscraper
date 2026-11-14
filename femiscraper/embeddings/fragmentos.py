"""Limpieza y fragmentación del texto que se indexa.

El modelo de embeddings lee una ventana acotada (512 tokens en e5). En lugar de
dejar que trunque la nota, se la parte en fragmentos solapados y se guarda un
vector por fragmento, cada uno con el título antepuesto.

`noticias.contenido` no se toca: la limpieza se aplica solo a lo que se indexa.
"""

import re
from typing import Protocol

VENTANA_TOKENS = 440
PASO_TOKENS = 220
MAX_TOKENS_TITULO = 48

# Una oración repetida se descarta solo si es larga: las cortas ("Sin embargo,
# no fue así.") se repiten legítimamente.
_MIN_LARGO_REPETIDA = 25

_PIE_WHATSAPP = re.compile(
    r"Recibí las noticias en tu celular sumándote al\s*Canal de WhatsApp.*\Z",
    re.DOTALL,
)
# El bloque son las etiquetas del artículo, pegadas, hasta el fin del párrafo.
_TEMAS_RELACIONADOS = re.compile(r"Temas relacionados[^\n]*")
# Corte de oración: fin de oración seguido (con o sin espacio, los scrapers
# pegan texto) de mayúscula o signo de apertura; o salto de línea.
_CORTE_ORACION = re.compile(r"((?<=[.!?…])[ \t]*(?=[A-ZÁÉÍÓÚÑ¿¡“\"«])|\s*\n\s*)")
_NO_ALFANUM = re.compile(r"\W+")


class Tokenizador(Protocol):
    def codificar(self, texto: str) -> list: ...

    def decodificar(self, tokens: list) -> str: ...


class TokenizadorPalabras:
    """Aproximación para embedders sin tokenizador local: un token por palabra."""

    def codificar(self, texto: str) -> list:
        return texto.split()

    def decodificar(self, tokens: list) -> str:
        return " ".join(tokens)


def _quitar_repetidas(texto: str) -> str:
    partes = _CORTE_ORACION.split(texto)
    vistas: set[str] = set()
    salida: list[str] = []
    # `partes` alterna oración, separador, oración, separador...
    for i in range(0, len(partes), 2):
        oracion = partes[i]
        separador = partes[i + 1] if i + 1 < len(partes) else ""
        clave = _NO_ALFANUM.sub("", oracion.lower())
        if len(clave) >= _MIN_LARGO_REPETIDA:
            if clave in vistas:
                continue
            vistas.add(clave)
        salida.append(oracion)
        salida.append(separador)
    return "".join(salida)


def texto_para_indexar(noticia) -> str:
    """Texto de la nota sin el relleno conocido de las fuentes. No modifica la nota."""
    texto = noticia.contenido or ""
    if noticia.fuente == "todojujuy":
        texto = _PIE_WHATSAPP.sub("", texto)
    elif noticia.fuente == "somosjujuy":
        texto = _TEMAS_RELACIONADOS.sub("", texto)
    texto = _quitar_repetidas(texto)
    return texto.strip()


def fragmentar(
    texto: str,
    tokenizador: Tokenizador,
    ventana: int = VENTANA_TOKENS,
    paso: int = PASO_TOKENS,
) -> list[str]:
    """Parte `texto` en ventanas solapadas de a lo sumo `ventana` tokens.

    Los fragmentos cubren todo el texto. El último va desde su inicio hasta el
    final y siempre aporta tokens nuevos (más de `ventana - paso`).
    """
    if not (0 < paso <= ventana):
        raise ValueError(f"se requiere 0 < paso <= ventana (paso={paso}, ventana={ventana})")
    texto = texto.strip()
    if not texto:
        return []
    tokens = tokenizador.codificar(texto)
    n = len(tokens)
    if n <= ventana:
        return [texto]
    # Se avanza de a `paso` hasta que una ventana alcanza el final del texto.
    inicios = list(range(0, n - ventana + paso, paso))
    return [tokenizador.decodificar(tokens[i : i + ventana]).strip() for i in inicios]


def texto_de_fragmento(titulo: str | None, fragmento: str, tokenizador: Tokenizador) -> str:
    """Texto que se manda al embedder: el título (acotado) antepuesto al fragmento."""
    titulo = (titulo or "").strip()
    if not titulo:
        return fragmento
    tokens = tokenizador.codificar(titulo)
    if len(tokens) > MAX_TOKENS_TITULO:
        titulo = tokenizador.decodificar(tokens[:MAX_TOKENS_TITULO]).strip()
    return f"{titulo}. {fragmento}"
