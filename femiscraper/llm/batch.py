"""Batch de extracción de la capa 2 vía LLM.

Orquesta: cola de relevantes → ExtractorLLM → persistencia.
Una noticia fallida no aborta el lote; se registra y se sigue.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy.orm import Session

from femiscraper.llm.extractor import ExtractorError, ExtractorLLM
from femiscraper.storage.repository import NoticiaRepository
from femiscraper.storage.schemas import Agresor, Victima

# Los campos UFEM solo tienen sentido en un caso concreto. Fuera de estos dos
# el modelo llena los huecos inventando (medido: 3 de 4 rechazadas con victima
# "Maria", que no figura en el texto), asi que se corta aca.
TIPOS_CON_UFEM = ("femicidio", "tentativa")

logger = logging.getLogger(__name__)

# Cada cuántas noticias reportar avance (una corrida de 100 tarda ~40 min)
_CADA = 10


def extraer_pendientes(
    session: Session,
    limit: int | None = None,
    umbral: float | None = None,
    force: bool = False,
    model: str | None = None,
    solo_pendientes: bool = True,
) -> dict[str, int]:
    """Extrae `tipo_caso` + UFEM de las relevantes en cola.

    Devuelve conteos: {por_tipo_caso, no_aplica, abstenciones, errores, total,
    con_ufem}. `no_aplica` son rechazos del modelo (la noticia no es violencia
    de género: falso positivo de la capa 1); `abstenciones` son dudas que quedan
    para revisión manual. Sin key configurada → `ExtractorError` (exit 1 en CLI).
    """
    repo = NoticiaRepository(session)
    extractor = ExtractorLLM(umbral_confianza=umbral, model=model)

    noticias = list(repo.cola_relevantes(
        solo_pendientes=solo_pendientes, limit=limit
    ))

    total = 0
    con_ufem = 0
    abstenciones = 0
    no_aplica = 0
    errores = 0
    por_tipo: dict[str, int] = {}

    total_cola = len(noticias)
    for i, noticia in enumerate(noticias, 1):
        if i % _CADA == 0:
            logger.info("capa 2: %d/%d procesadas", i, total_cola)
        try:
            resultado = extractor.extraer(noticia.titulo, noticia.contenido)
        except ExtractorError as exc:
            logger.warning("capa 2: fallo la noticia id=%s: %s", noticia.id, exc)
            errores += 1
            continue

        es_caso = resultado.tipo_caso in TIPOS_CON_UFEM
        victimas = (
            [Victima(nombre=resultado.victima, edad=resultado.victima_edad)]
            if es_caso and resultado.victima
            else []
        )
        agresores = (
            [Agresor(nombre=resultado.agresor)]
            if es_caso and resultado.agresor
            else []
        )
        campos_ufem = _campos_ufem(resultado) if es_caso else {}

        repo.persistir_extraccion(
            noticia.id,
            tipo_caso=resultado.tipo_caso,
            score_tipo_caso=resultado.confianza,
            llm_model=extractor._model,
            victimas=victimas,
            agresores=agresores,
            lugares=None,
            campos_ufem=campos_ufem,
            fuera_de_jujuy=resultado.fuera_de_jujuy,
            requiere_revision=resultado.requiere_revision,
            force=force,
        )

        total += 1
        if resultado.tipo_caso is None:
            # duda del modelo: queda para revisión manual
            abstenciones += 1
        elif resultado.tipo_caso == "no_aplica":
            # rechazo: no es violencia de género, no es un tipo de caso
            no_aplica += 1
        else:
            por_tipo[resultado.tipo_caso] = por_tipo.get(resultado.tipo_caso, 0) + 1
        if es_caso and (resultado.victima or resultado.agresor):
            con_ufem += 1

    session.commit()
    return {
        "total": total,
        "por_tipo_caso": por_tipo,
        "no_aplica": no_aplica,
        "abstenciones": abstenciones,
        "errores": errores,
        "con_ufem": con_ufem,
    }


def _campos_ufem(resultado) -> dict:
    """Mapea ResultadoExtraccion a campos UFEM persistibles (schema modelo)."""
    campos: dict = {}
    mapeo = {
        "vinculo": resultado.vinculo,
        "modalidad": resultado.modalidad,
        "lugar_tipo": resultado.lugar_tipo,
        "departamento": resultado.departamento,
        "municipio": resultado.municipio,
        "denuncias_previas": resultado.denuncias_previas,
        "estado_judicial": resultado.estado_judicial,
        "victima_menor": resultado.victima_menor,
        "victima_trans": resultado.victima_trans,
        "victima_pueblo_orig": resultado.victima_pueblo_orig,
        "victima_migrante": resultado.victima_migrante,
    }
    for campo, valor in mapeo.items():
        if valor is not None:
            campos[campo] = valor
    return campos

# Cada cuántas notas se hace commit en el reproceso de jurisdicción: una
# interrupción pierde a lo sumo este lote.
_LOTE_JURISDICCION = 25


def marcar_jurisdiccion_pendientes(
    session: Session,
    limit: int | None = None,
    hilos: int = 4,
    model: str | None = None,
) -> dict[str, int]:
    """Completa `fuera_de_jujuy` en las notas ya tipificadas que no lo tienen.

    Una llamada corta al LLM por nota; no toca `tipo_caso` ni los campos UFEM.
    Las llamadas van en paralelo (es espera de red) y la sesión se usa solo
    desde este hilo. Una nota fallida no aborta el lote. Es reanudable: toma
    las que siguen en NULL, incluidas las que el modelo dejó sin determinar.
    """
    if hilos < 1:
        raise ValueError(f"hilos debe ser >= 1, recibido: {hilos}")
    repo = NoticiaRepository(session)
    extractor = ExtractorLLM(model=model)
    pendientes = [
        (n.id, n.titulo, n.contenido) for n in repo.cola_jurisdiccion(limit=limit)
    ]

    def ubicar(item: tuple[int, str, str]) -> tuple[int, bool | None, str | None]:
        id_, titulo, contenido = item
        try:
            return id_, extractor.ubicar(titulo, contenido), None
        except ExtractorError as exc:
            return id_, None, str(exc)

    resumen = {"total": 0, "fuera": 0, "en_jujuy": 0, "sin_determinar": 0, "errores": 0}
    with ThreadPoolExecutor(max_workers=hilos) as pool:
        for i, (id_, valor, error) in enumerate(pool.map(ubicar, pendientes), 1):
            if error is not None:
                logger.warning("jurisdicción: falló la noticia id=%s: %s", id_, error)
                resumen["errores"] += 1
            else:
                repo.marcar_fuera_de_jujuy(id_, valor)
                resumen["total"] += 1
                clave = "sin_determinar" if valor is None else ("fuera" if valor else "en_jujuy")
                resumen[clave] += 1
            if i % _LOTE_JURISDICCION == 0:
                session.commit()
                logger.info("jurisdicción: %d/%d procesadas", i, len(pendientes))
    session.commit()
    return resumen


def format_resumen_jurisdiccion(resumen: dict) -> str:
    """Resumen legible de una corrida del reproceso de jurisdicción."""
    return "\n".join(
        [
            f"Jurisdicción completada: {resumen['total']} noticias",
            f"  en Jujuy: {resumen['en_jujuy']}",
            f"  fuera de Jujuy: {resumen['fuera']}",
            f"  sin determinar: {resumen['sin_determinar']}",
            f"  errores: {resumen['errores']}",
        ]
    )


def format_resumen_extraccion(resumen: dict) -> str:
    """Resumen legible de una corrida de extracción (capa 2)."""
    lineas = [f"Extracción completada: {resumen['total']} noticias"]
    for clase, count in sorted(
        resumen["por_tipo_caso"].items(), key=lambda x: -x[1]
    ):
        lineas.append(f"  {clase}: {count}")
    lineas.append(f"  no_aplica: {resumen['no_aplica']}")
    lineas.append(f"  abstenciones (revisión manual): {resumen['abstenciones']}")
    lineas.append(f"  con campos UFEM: {resumen['con_ufem']}")
    lineas.append(f"  errores: {resumen['errores']}")
    return "\n".join(lineas)
