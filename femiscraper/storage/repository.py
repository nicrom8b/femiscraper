import random
from collections.abc import Iterator
from datetime import date
from enum import Enum

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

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
            embeddings_ok=False,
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

    def sin_embedding(self) -> Iterator[Noticia]:
        yield from self._session.scalars(
            select(Noticia).where(
                Noticia.embeddings_ok == False,  # noqa: E712
                Noticia.clasificacion != "irrelevante",
            )
        )

    def marcar_embedding_ok(self, id: int, chroma_id: str) -> None:
        noticia = self._session.get(Noticia, id)
        if noticia:
            noticia.chroma_id = chroma_id
            noticia.embeddings_ok = True
            self._session.flush()

    # --- F5/F6: consultas RAG y MCP ---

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

    def buscar_texto(self, termino: str) -> list[Noticia]:
        return list(
            self._session.scalars(
                select(Noticia).where(
                    Noticia.contenido.ilike(f"%{termino}%")
                    | Noticia.titulo.ilike(f"%{termino}%")
                )
            )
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
