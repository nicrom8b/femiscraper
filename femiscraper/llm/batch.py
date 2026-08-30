"""Batch de extracción de la capa 2 vía LLM.

Orquesta: cola de relevantes → ExtractorLLM → persistencia.
Una noticia fallida no aborta el lote; se registra y se sigue.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from femiscraper.llm.extractor import ExtractorError, ExtractorLLM
from femiscraper.storage.repository import NoticiaRepository
from femiscraper.storage.schemas import Agresor, Victima


def extraer_pendientes(
    session: Session,
    limit: int | None = None,
    umbral: float | None = None,
    force: bool = False,
    model: str | None = None,
    solo_sin_tipo_caso: bool = True,
) -> dict[str, int]:
    """Extrae `tipo_caso` + UFEM de las relevantes en cola.

    Devuelve conteos: {por_tipo_caso, abstenciones, errores, total, con_ufem}.
    Sin key configurada → `ExtractorError` (exit 1 en el CLI).
    """
    repo = NoticiaRepository(session)
    extractor = ExtractorLLM(umbral_confianza=umbral, model=model)

    noticias = list(repo.cola_relevantes(
        solo_sin_tipo_caso=solo_sin_tipo_caso, limit=limit
    ))

    total = 0
    con_ufem = 0
    abstenciones = 0
    errores = 0
    por_tipo: dict[str, int] = {}

    for noticia in noticias:
        try:
            resultado = extractor.extraer(noticia.titulo, noticia.contenido)
        except ExtractorError:
            errores += 1
            continue

        victimas = (
            [Victima(nombre=resultado.victima, edad=resultado.victima_edad)]
            if resultado.victima
            else []
        )
        agresores = (
            [Agresor(nombre=resultado.agresor)] if resultado.agresor else []
        )
        campos_ufem = _campos_ufem(resultado)

        repo.persistir_extraccion(
            noticia.id,
            tipo_caso=resultado.tipo_caso,
            score_tipo_caso=resultado.confianza,
            llm_model=extractor._model,
            victimas=victimas,
            agresores=agresores,
            lugares=None,
            campos_ufem=campos_ufem,
            force=force,
        )

        total += 1
        if resultado.tipo_caso is None or resultado.requiere_revision:
            abstenciones += 1
        else:
            por_tipo[resultado.tipo_caso] = por_tipo.get(resultado.tipo_caso, 0) + 1
        if resultado.victima or resultado.agresor:
            con_ufem += 1

    session.commit()
    return {
        "total": total,
        "por_tipo_caso": por_tipo,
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