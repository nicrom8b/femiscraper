import random
from collections.abc import Iterator
from datetime import date, datetime, timezone
from enum import Enum
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from femiscraper.config import settings
from femiscraper.storage.models import Noticia
from femiscraper.storage.schemas import Agresor, Lugar, Victima


class GuardarResult(str, Enum):
    GUARDADA = "guardada"
    DUPLICADA = "duplicada"
    INVALIDA = "invalida"


class NoticiaRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    # --- F2: ingesta ---

    def existe(self, url: str) -> bool:
        return self._session.execute(
            select(Noticia.id).where(Noticia.url == url)
        ).scalar_one_or_none() is not None

    def guardar(self, articulo: object) -> tuple[GuardarResult, Noticia | None]:
        if self.existe(articulo.url):
            return GuardarResult.DUPLICADA, None

        noticia = Noticia(
            url=articulo.url,
            fuente=articulo.fuente,
            titulo=articulo.titulo,
            contenido=articulo.contenido,
            contenido_crudo=getattr(articulo, "contenido_crudo", None),
            fecha=articulo.fecha,
            clasificacion="sin_clasificar",
        )
        try:
            self._session.add(noticia)
            self._session.flush()
            return GuardarResult.GUARDADA, noticia
        except IntegrityError:
            self._session.rollback()
            return GuardarResult.DUPLICADA, None
        except Exception:
            self._session.rollback()
            return GuardarResult.INVALIDA, None

    # --- F3: clasificación NLP ---

    def sin_clasificar(self) -> Iterator[Noticia]:
        yield from self._session.scalars(
            select(Noticia).where(Noticia.clasificacion == "sin_clasificar")
        )

    def actualizar_clasificacion(
        self, id: int, clasificacion: str, score: float
    ) -> None:
        noticia = self._session.get(Noticia, id)
        if noticia:
            noticia.clasificacion = clasificacion
            noticia.score_clasificacion = score
            self._session.flush()

    def actualizar_entidades(
        self,
        id: int,
        victimas: list[Victima],
        agresores: list[Agresor],
        lugares: list[Lugar],
    ) -> None:
        noticia = self._session.get(Noticia, id)
        if noticia:
            noticia.victimas = [v.model_dump() for v in victimas]
            noticia.agresores = [a.model_dump() for a in agresores]
            noticia.lugares = [loc.model_dump() for loc in lugares]
            self._session.flush()

    def actualizar_contexto_ufem(self, id: int, **campos: object) -> None:
        noticia = self._session.get(Noticia, id)
        if noticia:
            for campo, valor in campos.items():
                setattr(noticia, campo, valor)
            self._session.flush()

    # --- F4: embeddings ---

    def pendientes_de_embedding(self, include_unclassified: bool = False) -> Iterator[Noticia]:
        clasificaciones = ["femicidio", "tentativa"]
        if include_unclassified:
            clasificaciones.append("sin_clasificar")
        yield from self._session.scalars(
            select(Noticia)
            .where(
                Noticia.embedding.is_(None),
                Noticia.clasificacion.in_(clasificaciones),
            )
            .order_by(Noticia.fecha.desc())
        )

    def guardar_embedding(self, id: int, vector: list[float], model: str) -> None:
        if len(vector) != settings.EMBEDDING_DIM:
            raise ValueError(
                f"Vector dim mismatch: esperado {settings.EMBEDDING_DIM}, recibido {len(vector)}"
            )
        noticia = self._session.get(Noticia, id)
        if noticia:
            noticia.embedding = vector
            noticia.embedding_model = model
            noticia.embedding_at = datetime.now(timezone.utc)
            self._session.flush()

    def buscar_por_similitud(
        self,
        query_vec: list[float],
        top_k: int = 5,
        filtros: dict | None = None,
    ) -> list[tuple[Noticia, float]]:
        stmt = (
            select(Noticia, Noticia.embedding.cosine_distance(query_vec).label("distancia"))
            .where(Noticia.embedding.is_not(None))
            .order_by(text("distancia ASC"))
            .limit(top_k)
        )
        if filtros:
            if "clasificacion" in filtros:
                val = filtros["clasificacion"]
                if isinstance(val, (list, tuple, set, frozenset)):
                    stmt = stmt.where(Noticia.clasificacion.in_(list(val)))
                else:
                    stmt = stmt.where(Noticia.clasificacion == val)
            if "fuente" in filtros:
                val = filtros["fuente"]
                if isinstance(val, (list, tuple, set, frozenset)):
                    stmt = stmt.where(Noticia.fuente.in_(list(val)))
                else:
                    stmt = stmt.where(Noticia.fuente == val)
            if "fecha_desde" in filtros:
                stmt = stmt.where(Noticia.fecha >= filtros["fecha_desde"])
            if "fecha_hasta" in filtros:
                stmt = stmt.where(Noticia.fecha <= filtros["fecha_hasta"])
        rows = self._session.execute(stmt).all()
        return [(noticia, float(distancia)) for noticia, distancia in rows]

    # --- F5/F6: consultas RAG y MCP ---

    def obtener_por_id(self, id: int) -> Noticia | None:
        return self._session.get(Noticia, id)

    def agregados(
        self,
        fecha_desde: date | None = None,
        fecha_hasta: date | None = None,
    ) -> dict[str, Any]:
        def aplicar_rango(stmt):
            if fecha_desde is not None:
                stmt = stmt.where(Noticia.fecha >= fecha_desde)
            if fecha_hasta is not None:
                stmt = stmt.where(Noticia.fecha <= fecha_hasta)
            return stmt

        total_stmt = aplicar_rango(select(func.count(Noticia.id)))
        total = self._session.scalar(total_stmt) or 0

        def contar_por(columna) -> dict[str, int]:
            stmt = aplicar_rango(
                select(columna, func.count(Noticia.id))
                .where(columna.is_not(None))
                .group_by(columna)
            )
            return {str(k): int(v) for k, v in self._session.execute(stmt).all() if v}

        return {
            "total": int(total),
            "por_clasificacion": contar_por(Noticia.clasificacion),
            "por_fuente": contar_por(Noticia.fuente),
            "por_departamento": contar_por(Noticia.departamento),
        }

    def por_fuente(self, fuente: str) -> list[Noticia]:
        return list(
            self._session.scalars(select(Noticia).where(Noticia.fuente == fuente))
        )

    def por_departamento(self, departamento: str) -> list[Noticia]:
        return list(
            self._session.scalars(
                select(Noticia).where(Noticia.departamento == departamento)
            )
        )

    def por_rango_fechas(self, desde: date, hasta: date) -> list[Noticia]:
        return list(
            self._session.scalars(
                select(Noticia).where(Noticia.fecha >= desde, Noticia.fecha <= hasta)
            )
        )

    def femicidios_confirmados(self) -> list[Noticia]:
        return list(
            self._session.scalars(
                select(Noticia).where(
                    Noticia.clasificacion.in_(["femicidio", "tentativa"])
                )
            )
        )

    def listar_por_filtros(
        self,
        fuente: str | None = None,
        departamento: str | None = None,
        fecha_desde: date | None = None,
        fecha_hasta: date | None = None,
        clasificacion: list[str] | None = None,
        limit: int = 50,
    ) -> list[Noticia]:
        stmt = select(Noticia).order_by(Noticia.fecha.desc()).limit(limit)
        if fuente is not None:
            stmt = stmt.where(Noticia.fuente == fuente)
        if departamento is not None:
            stmt = stmt.where(Noticia.departamento == departamento)
        if fecha_desde is not None:
            stmt = stmt.where(Noticia.fecha >= fecha_desde)
        if fecha_hasta is not None:
            stmt = stmt.where(Noticia.fecha <= fecha_hasta)
        if clasificacion is not None:
            stmt = stmt.where(Noticia.clasificacion.in_(clasificacion))
        return list(self._session.scalars(stmt))

    def buscar_texto(self, termino: str, limit: int | None = None) -> list[Noticia]:
        stmt = select(Noticia).where(
            Noticia.contenido.ilike(f"%{termino}%")
            | Noticia.titulo.ilike(f"%{termino}%")
        )
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(
            self._session.scalars(stmt)
        )

    # --- dataset ---

    def contar_por_fuente(self, fuente: str) -> int:
        return self._session.scalar(
            select(func.count(Noticia.id)).where(Noticia.fuente == fuente)
        ) or 0

    def muestrear_fuente(self, fuente: str, n: int, seed: int) -> list[Noticia]:
        ids = list(self._session.scalars(
            select(Noticia.id).where(Noticia.fuente == fuente)
        ))
        if not ids:
            return []
        rng = random.Random(seed)
        selected_ids = rng.sample(ids, min(n, len(ids)))
        return list(self._session.scalars(
            select(Noticia).where(Noticia.id.in_(selected_ids))
        ))
