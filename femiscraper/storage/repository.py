import random
from collections.abc import Iterator
from datetime import date, datetime, timezone
from enum import Enum
from typing import Any

from sqlalchemy import and_, case, delete, func, null, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from femiscraper.config import settings
from femiscraper.storage.models import McpConsulta, Noticia, NoticiaFragmento, RevisionCapa2
from femiscraper.storage.schemas import Agresor, Lugar, Victima

# Tipos de nota que llevan marca de jurisdicción (`fuera_de_jujuy`).
TIPOS_CON_JURISDICCION = ("femicidio", "tentativa", "contexto")
TIPOS_CASO = ("femicidio", "tentativa")
TIPOS_REVISION = ("femicidio", "tentativa", "contexto", "no_aplica")
ORIGENES_REVISION = ("muestra_aleatoria", "cola_priorizada", "puntual")
# Campos UFEM: describen un caso concreto (mismo listado que la migración 0008).
CAMPOS_UFEM_JSON = ("victimas", "agresores", "lugares")
CAMPOS_UFEM_SIMPLES = (
    "vinculo", "modalidad", "lugar_tipo", "departamento", "municipio",
    "denuncias_previas", "victima_menor", "victima_adulta_mayor", "victima_trans",
    "victima_migrante", "victima_pueblo_orig", "victima_discapacidad",
)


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

    def existe_prefijo(self, prefijo: str) -> bool:
        """¿Hay alguna noticia cuya URL empiece por `prefijo`?

        Para medios cuya URL varía en el slug pero no en el id (Pregón: el
        listado trae a veces el slug truncado y el sitemap el completo).
        """
        return self._session.execute(
            select(Noticia.id).where(Noticia.url.startswith(prefijo, autoescape=True)).limit(1)
        ).first() is not None

    def commit(self) -> None:
        """Persiste lo acumulado. Usado por el runner para no perder corridas largas."""
        self._session.commit()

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

    def pendientes_de_embedding(
        self, include_unclassified: bool = False, reindexar: bool = False
    ) -> Iterator[Noticia]:
        """Notas a indexar. «Indexada» es `embedding_at IS NOT NULL`.

        Con `reindexar` devuelve todas las del alcance, estén o no indexadas.
        """
        clasificaciones = ["relevante"]
        if include_unclassified:
            clasificaciones.append("sin_clasificar")
        stmt = select(Noticia).where(Noticia.clasificacion.in_(clasificaciones))
        if not reindexar:
            stmt = stmt.where(Noticia.embedding_at.is_(None))
        yield from self._session.scalars(stmt.order_by(Noticia.fecha.desc()))

    def guardar_fragmentos(
        self, id: int, fragmentos: list[tuple[str, list[float]]], model: str
    ) -> None:
        """Reemplaza todos los fragmentos de la nota y la marca como indexada."""
        if not fragmentos:
            raise ValueError(f"noticia id={id}: no hay fragmentos para guardar")
        for _, vector in fragmentos:
            if len(vector) != settings.EMBEDDING_DIM:
                raise ValueError(
                    f"Vector dim mismatch: esperado {settings.EMBEDDING_DIM}, recibido {len(vector)}"
                )
        noticia = self._session.get(Noticia, id)
        if noticia is None:
            return
        self._session.execute(
            delete(NoticiaFragmento).where(NoticiaFragmento.noticia_id == id)
        )
        self._session.add_all(
            NoticiaFragmento(
                noticia_id=id,
                orden=orden,
                texto=texto,
                embedding=vector,
                embedding_model=model,
            )
            for orden, (texto, vector) in enumerate(fragmentos)
        )
        noticia.embedding_model = model
        noticia.embedding_at = datetime.now(timezone.utc)
        self._session.flush()

    def quitar_del_indice(self, id: int) -> None:
        """Saca la nota del índice: borra fragmentos y estado de indexado."""
        self._session.execute(
            delete(NoticiaFragmento).where(NoticiaFragmento.noticia_id == id)
        )
        noticia = self._session.get(Noticia, id)
        if noticia is not None:
            noticia.embedding_model = None
            noticia.embedding_at = None
            self._session.flush()

    def buscar_por_similitud(
        self,
        query_vec: list[float],
        top_k: int = 5,
        filtros: dict | None = None,
    ) -> list[tuple[Noticia, float]]:
        """Notas puntuadas por su fragmento más cercano; cada nota una sola vez.

        Varios de los fragmentos más cercanos pueden ser de la misma nota, así
        que se piden de más y se agrupa. Mientras no alcance, se duplica el límite.
        """
        # Con filtros selectivos el índice HNSW devolvería menos filas que las
        # pedidas; la búsqueda iterativa (pgvector >= 0.8) sigue recorriendo.
        self._session.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
        distancia = NoticiaFragmento.embedding.cosine_distance(query_vec).label("distancia")
        limite = max(top_k * 4, 40)
        mejores: dict[int, float] = {}
        # Termina seguro: el límite crece hasta superar el total de fragmentos.
        while True:
            stmt = (
                select(NoticiaFragmento.noticia_id, distancia)
                .join(Noticia, Noticia.id == NoticiaFragmento.noticia_id)
                .order_by(text("distancia ASC"))
                .limit(limite)
            )
            stmt = _aplicar_filtros_similitud(stmt, filtros)
            rows = self._session.execute(stmt).all()
            mejores = {}
            for noticia_id, dist in rows:
                dist = float(dist)
                if noticia_id not in mejores or dist < mejores[noticia_id]:
                    mejores[noticia_id] = dist
            if len(mejores) >= top_k or len(rows) < limite:
                break
            limite *= 2
        # `relaxed_order` no garantiza el orden exacto: se ordena acá.
        top = sorted(mejores.items(), key=lambda par: par[1])[:top_k]
        if not top:
            return []
        noticias = {
            n.id: n
            for n in self._session.scalars(
                select(Noticia).where(Noticia.id.in_([nid for nid, _ in top]))
            )
        }
        return [(noticias[nid], dist) for nid, dist in top if nid in noticias]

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

        # Jurisdicción de las relevantes: las irrelevantes no la tienen.
        fila = self._session.execute(
            aplicar_rango(
                select(
                    func.count(Noticia.id).filter(Noticia.fuera_de_jujuy.is_(True)),
                    func.count(Noticia.id).filter(Noticia.fuera_de_jujuy.is_(False)),
                    func.count(Noticia.id).filter(Noticia.fuera_de_jujuy.is_(None)),
                ).where(Noticia.clasificacion == "relevante")
            )
        ).one()

        return {
            "total": int(total),
            "por_jurisdiccion": {
                "fuera_de_jujuy": int(fila[0]),
                "en_jujuy": int(fila[1]),
                "sin_determinar": int(fila[2]),
            },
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
                    Noticia.tipo_caso.in_(["femicidio", "tentativa"])
                )
            )
        )

    # --- Capa 2 vía LLM ---

    def cola_relevantes(
        self,
        solo_pendientes: bool = False,
        limit: int | None = None,
    ) -> Iterator[Noticia]:
        """Cola de noticias `relevante` para extracción LLM (spec storage).

        Excluye `irrelevante` y `sin_clasificar`. Con `solo_pendientes` deja
        solo las que nunca pasaron por la capa 2: sin `tipo_caso` (ni manual ni
        del LLM) y sin `llm_model`. Mirar solo `tipo_caso IS NULL` devolvía una
        y otra vez las que el LLM ya había marcado como duda.
        """
        stmt = select(Noticia).where(Noticia.clasificacion == "relevante")
        if solo_pendientes:
            stmt = stmt.where(
                Noticia.tipo_caso.is_(None), Noticia.llm_model.is_(None)
            )
        stmt = stmt.order_by(Noticia.fecha.desc())
        if limit is not None:
            stmt = stmt.limit(limit)
        yield from self._session.scalars(stmt)

    def resetear_extraccion_llm(self) -> int:
        """Devuelve a la cola todo lo que extrajo el LLM. No toca lo manual.

        Sirve para re-correr la capa 2 con una versión nueva del prompt y dejar
        el corpus con una sola versión. Las etiquetas manuales se distinguen
        porque tienen `llm_model IS NULL`.

        Deshace también la degradación del segundo filtro: las `no_aplica`
        vuelven a `relevante`. El embedding no se restaura acá — lo regenera el
        stage `embed` del `ingest`.
        """
        noticias = list(
            self._session.scalars(
                select(Noticia).where(
                    Noticia.llm_model.is_not(None), Noticia.tipo_caso_origen == "llm"
                )
            )
        )
        for noticia in noticias:
            if noticia.tipo_caso == "no_aplica":
                noticia.clasificacion = "relevante"
            noticia.tipo_caso = None
            noticia.score_tipo_caso = None
            noticia.llm_model = None
            noticia.llm_fecha_extraccion = None
            noticia.requiere_revision = None
            noticia.fuera_de_jujuy = None
        self._session.flush()
        return len(noticias)

    def cola_jurisdiccion(self, limit: int | None = None) -> list[Noticia]:
        """Relevantes ya tipificadas que todavía no tienen jurisdicción."""
        stmt = (
            select(Noticia)
            .where(
                Noticia.clasificacion == "relevante",
                Noticia.tipo_caso.in_(TIPOS_CON_JURISDICCION),
                Noticia.fuera_de_jujuy.is_(None),
            )
            .order_by(Noticia.fecha.desc(), Noticia.id.desc())
        )
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(self._session.scalars(stmt))

    def marcar_fuera_de_jujuy(self, id: int, valor: bool | None) -> None:
        """Escribe solo la jurisdicción; no toca tipo_caso ni los campos UFEM."""
        noticia = self._session.get(Noticia, id)
        if noticia is None:
            raise ValueError(f"noticia con id={id} no existe")
        noticia.fuera_de_jujuy = valor
        self._session.flush()

    def persistir_extraccion(
        self,
        id: int,
        *,
        tipo_caso: str | None,
        score_tipo_caso: float | None,
        llm_model: str,
        requiere_revision: bool | None = None,
        victimas: list[Victima] | None = None,
        agresores: list[Agresor] | None = None,
        lugares: list[Lugar] | None = None,
        campos_ufem: dict | None = None,
        fuera_de_jujuy: bool | None = None,
        force: bool = False,
    ) -> None:
        """Persiste un resultado de extracción LLM en una transacción.

        Invariante: `tipo_caso IN (femicidio, tentativa, contexto) ⟹ relevante`.
        Solo escribe si la noticia entra como `relevante`. No sobrescribe
        `tipo_caso` existente sin `force=True`.

        `no_aplica` es la excepción: la capa 2 actúa de segundo filtro y corrige
        el falso positivo de la capa 1 → degrada `clasificacion` a `irrelevante`
        y la saca del índice del RAG (vector y fragmentos, ver `quitar_del_indice`). El `tipo_caso` se conserva para auditoría:
        junto a `llm_model` y `score_tipo_caso` documenta quién lo rechazó.
        """
        noticia = self._session.get(Noticia, id)
        if noticia is None:
            raise ValueError(f"noticia con id={id} no existe")
        if noticia.clasificacion != "relevante":
            raise ValueError(
                f"noticia id={id} con clasificacion '{noticia.clasificacion}' "
                "no puede recibir tipo_caso (invariante capa 2)"
            )

        ya_etiquetada = noticia.tipo_caso is not None or noticia.tipo_caso_origen == "manual"
        if ya_etiquetada and not force:
            # No sobrescribimos la etiqueta manual por default
            return
        noticia.tipo_caso_origen = "llm"

        if tipo_caso is not None:
            noticia.tipo_caso = tipo_caso
        if tipo_caso == "no_aplica":
            # Segundo filtro: no es del tema, sale del corpus relevante y del índice
            noticia.clasificacion = "irrelevante"
            self.quitar_del_indice(id)
        noticia.score_tipo_caso = score_tipo_caso
        noticia.requiere_revision = requiere_revision
        noticia.llm_model = llm_model
        noticia.llm_fecha_extraccion = datetime.now(timezone.utc)
        # La jurisdicción vale para cualquier nota del tema, no solo para los
        # casos; en un rechazo o una abstención no significa nada.
        noticia.fuera_de_jujuy = (
            fuera_de_jujuy if tipo_caso in TIPOS_CON_JURISDICCION else None
        )

        # Los campos UFEM describen un caso concreto. Sobre `contexto` o
        # `no_aplica` el modelo los llena inventando (medido: nombres de victima
        # que no figuran en el texto), asi que se descartan acá también.
        if tipo_caso not in ("femicidio", "tentativa"):
            victimas, agresores, lugares, campos_ufem = None, None, None, None

        if victimas or agresores or lugares:
            noticia.victimas = [v.model_dump() for v in (victimas or [])]
            noticia.agresores = [a.model_dump() for a in (agresores or [])]
            noticia.lugares = [loc.model_dump() for loc in (lugares or [])]

        if campos_ufem:
            for campo, valor in campos_ufem.items():
                setattr(noticia, campo, valor)

        self._session.flush()

    # --- Revisión humana de la capa 2 (revisar-capa2) ---

    def registrar_revision(
        self,
        id: int,
        *,
        accion: str,
        origen: str,
        revisado_por: str,
        tipo_caso: str | None = None,
        fuera_de_jujuy: bool | None = None,
        semilla: int | None = None,
        nota: str | None = None,
    ) -> RevisionCapa2:
        """Corrige o confirma una salida de la capa 2 y la registra con su estado anterior.

        Toda revisión deja la nota como corrección manual (`tipo_caso_origen =
        'manual'`, sin `llm_model` ni score) y `requiere_revision = false`.
        """
        if accion not in ("corregir", "confirmar"):
            raise ValueError(f"acción inválida: {accion!r}")
        if origen not in ORIGENES_REVISION:
            raise ValueError(f"origen inválido: {origen!r} (válidos: {', '.join(ORIGENES_REVISION)})")
        if origen == "muestra_aleatoria" and semilla is None:
            raise ValueError("una revisión de muestra aleatoria necesita la semilla")
        if not revisado_por or not revisado_por.strip():
            raise ValueError("falta quién revisó")
        noticia = self._session.get(Noticia, id)
        if noticia is None:
            raise ValueError(f"noticia con id={id} no existe")
        es_rechazo = noticia.tipo_caso == "no_aplica"
        if accion == "confirmar":
            if not es_rechazo:
                raise ValueError(f"noticia id={id} no es un rechazo: no hay nada que confirmar")
            if tipo_caso not in (None, "no_aplica"):
                raise ValueError("confirmar no cambia el tipo: usá corregir")
            tipo_caso = "no_aplica"
        else:
            if tipo_caso not in TIPOS_REVISION:
                raise ValueError(f"tipo_caso inválido: {tipo_caso!r} (válidos: {', '.join(TIPOS_REVISION)})")
            if noticia.clasificacion != "relevante" and not es_rechazo:
                raise ValueError(
                    f"noticia id={id} con clasificacion '{noticia.clasificacion}' no es una "
                    "salida de la capa 2 (ni relevante ni rechazo)"
                )

        revision = RevisionCapa2(
            noticia_id=id,
            accion=accion,
            origen=origen,
            semilla=semilla,
            clasificacion_anterior=noticia.clasificacion,
            tipo_caso_anterior=noticia.tipo_caso,
            fuera_de_jujuy_anterior=noticia.fuera_de_jujuy,
            llm_model_anterior=noticia.llm_model,
            score_tipo_caso_anterior=noticia.score_tipo_caso,
            requiere_revision_anterior=noticia.requiere_revision,
            revisado_por=revisado_por.strip(),
            nota=nota,
        )

        if tipo_caso == "no_aplica":
            if not es_rechazo:
                self.quitar_del_indice(id)
            noticia.clasificacion = "irrelevante"
            noticia.fuera_de_jujuy = None
        else:
            noticia.clasificacion = "relevante"
            if fuera_de_jujuy is not None:
                noticia.fuera_de_jujuy = fuera_de_jujuy
        if tipo_caso not in TIPOS_CASO:
            for campo in CAMPOS_UFEM_JSON:
                setattr(noticia, campo, null())
            for campo in CAMPOS_UFEM_SIMPLES:
                setattr(noticia, campo, None)
            noticia.estado_judicial = "sin_dato"
            noticia.contexto_femicida = "sin_clasificar"
        noticia.tipo_caso = tipo_caso
        noticia.tipo_caso_origen = "manual"
        noticia.llm_model = None
        noticia.llm_fecha_extraccion = None
        noticia.score_tipo_caso = None
        noticia.requiere_revision = False

        revision.clasificacion_nueva = noticia.clasificacion
        revision.tipo_caso_nuevo = noticia.tipo_caso
        revision.fuera_de_jujuy_nuevo = noticia.fuera_de_jujuy
        self._session.add(revision)
        self._session.flush()
        self._session.refresh(noticia)
        return revision

    def cola_dudas(self, limit: int | None = None) -> list[Noticia]:
        """Dudas de la capa 2: primero sin tipo, luego femicidio, tentativa, contexto."""
        prioridad = case(
            (Noticia.tipo_caso.is_(None), 0),
            (Noticia.tipo_caso == "femicidio", 1),
            (Noticia.tipo_caso == "tentativa", 2),
            else_=3,
        )
        stmt = (
            select(Noticia)
            .where(
                Noticia.clasificacion == "relevante",
                Noticia.requiere_revision.is_(True),
                Noticia.tipo_caso_origen == "llm",
            )
            .order_by(prioridad, Noticia.fecha.desc(), Noticia.id.desc())
        )
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(self._session.scalars(stmt))

    def _rechazos_del_llm(self):
        return select(Noticia).where(
            Noticia.tipo_caso == "no_aplica", Noticia.tipo_caso_origen == "llm"
        )

    def cola_rechazos(self, limit: int | None = None) -> list[Noticia]:
        """Rechazos sin revisar, los que la capa 1 veía más relevantes primero."""
        stmt = self._rechazos_del_llm().order_by(
            Noticia.score_clasificacion.desc().nulls_last(), Noticia.id.desc()
        )
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(self._session.scalars(stmt))

    def muestra_rechazos(self, semilla: int, n: int) -> list[Noticia]:
        """Muestra aleatoria reproducible de rechazos sin revisar (md5 de id y semilla)."""
        if n < 1:
            raise ValueError("n debe ser al menos 1")
        orden = func.md5(func.concat(Noticia.id, ":", str(semilla)))
        stmt = self._rechazos_del_llm().order_by(orden).limit(n)
        return list(self._session.scalars(stmt))

    def revisiones(self) -> list[RevisionCapa2]:
        return list(self._session.scalars(select(RevisionCapa2).order_by(RevisionCapa2.id)))

    def dias_con_notas_por_fuente(self, desde: date) -> dict[str, list[date]]:
        """Días distintos con notas guardadas (`fecha_scraping`) por fuente, desde `desde`."""
        dia = func.date(Noticia.fecha_scraping)
        filas = self._session.execute(
            select(Noticia.fuente, dia)
            .where(Noticia.fecha_scraping >= desde)
            .group_by(Noticia.fuente, dia)
            .order_by(Noticia.fuente, dia)
        ).all()
        resultado: dict[str, list[date]] = {}
        for fuente, d in filas:
            resultado.setdefault(fuente, []).append(d)
        return resultado

    def correcciones_para_exportar(self) -> list:
        """Notas corregidas a mano a un tipo del set dorado, con la nota de su última revisión."""
        ultima = (
            select(RevisionCapa2.noticia_id, func.max(RevisionCapa2.id).label("rev_id"))
            .group_by(RevisionCapa2.noticia_id)
            .subquery()
        )
        stmt = (
            select(
                Noticia.id, Noticia.fuente, Noticia.fecha, Noticia.url, Noticia.titulo,
                Noticia.contenido, Noticia.tipo_caso, RevisionCapa2.nota,
            )
            .join(ultima, ultima.c.noticia_id == Noticia.id)
            .join(RevisionCapa2, RevisionCapa2.id == ultima.c.rev_id)
            .where(
                Noticia.tipo_caso_origen == "manual",
                Noticia.tipo_caso.in_(TIPOS_CON_JURISDICCION),
            )
            .order_by(Noticia.id)
        )
        return list(self._session.execute(stmt))

    def conteo_dudas(self) -> tuple[int, int]:
        """(dudas, relevantes)."""
        dudas, relevantes = self._session.execute(
            select(
                func.count(Noticia.id).filter(Noticia.requiere_revision.is_(True)),
                func.count(Noticia.id),
            ).where(Noticia.clasificacion == "relevante")
        ).one()
        return dudas, relevantes

    def listar_por_filtros(
        self,
        fuente: str | None = None,
        departamento: str | None = None,
        fecha_desde: date | None = None,
        fecha_hasta: date | None = None,
        clasificacion: list[str] | None = None,
        tipo_caso: list[str] | None = None,
        limit: int = 50,
        offset: int = 0,
        fuera_de_jujuy: bool | None = None,
    ) -> list[Noticia]:
        # Desempate por id: sin él, las noticias del mismo día pueden repetirse
        # o perderse entre páginas.
        stmt = (
            select(Noticia)
            .order_by(Noticia.fecha.desc(), Noticia.id.desc())
            .limit(limit)
            .offset(offset)
        )
        stmt = _aplicar_filtros_listado(
            stmt, fuente, departamento, fecha_desde, fecha_hasta, clasificacion, tipo_caso,
            fuera_de_jujuy,
        )
        return list(self._session.scalars(stmt))

    def contar_por_filtros(
        self,
        fuente: str | None = None,
        departamento: str | None = None,
        fecha_desde: date | None = None,
        fecha_hasta: date | None = None,
        clasificacion: list[str] | None = None,
        tipo_caso: list[str] | None = None,
        fuera_de_jujuy: bool | None = None,
    ) -> int:
        stmt = _aplicar_filtros_listado(
            select(func.count(Noticia.id)),
            fuente, departamento, fecha_desde, fecha_hasta, clasificacion, tipo_caso,
            fuera_de_jujuy,
        )
        return self._session.scalar(stmt) or 0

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


def _aplicar_filtros_similitud(stmt, filtros: dict | None):
    """Filtros de la búsqueda semántica, siempre sobre columnas de `Noticia`."""
    if not filtros:
        return stmt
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
    if "tipo_caso" in filtros:
        stmt = stmt.where(_condicion_tipo_caso(filtros["tipo_caso"]))
    if filtros.get("fuera_de_jujuy") is not None:
        stmt = stmt.where(_condicion_fuera_de_jujuy(filtros["fuera_de_jujuy"]))
    return stmt


def _condicion_fuera_de_jujuy(fuera: bool):
    """`True`: solo las marcadas fuera de Jujuy. `False`: todo menos esas.

    Una nota sin determinar (NULL) no se trata como "fuera": los medios son
    jujeños y excluirla por duda haría perder casos locales.
    """
    if fuera:
        return Noticia.fuera_de_jujuy.is_(True)
    return Noticia.fuera_de_jujuy.is_not(True)


def _condicion_tipo_caso(tipo_caso: list[str]):
    """`tipo_caso IN (...)` más las abstenciones de la capa 2.

    Una abstención (`tipo_caso` NULL, `requiere_revision` true) puede ser de
    cualquier tipo: se incluye en todo filtro para no perder un posible caso.
    """
    return or_(
        Noticia.tipo_caso.in_(list(tipo_caso)),
        and_(
            Noticia.tipo_caso.is_(None),
            Noticia.requiere_revision.is_(True),
            Noticia.clasificacion == "relevante",
        ),
    )


def _aplicar_filtros_listado(
    stmt, fuente, departamento, fecha_desde, fecha_hasta, clasificacion, tipo_caso,
    fuera_de_jujuy=None,
):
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
    if tipo_caso is not None:
        stmt = stmt.where(_condicion_tipo_caso(tipo_caso))
    if fuera_de_jujuy is not None:
        stmt = stmt.where(_condicion_fuera_de_jujuy(fuera_de_jujuy))
    return stmt


class ConsultaMcpRepository:
    """Registro de llamadas a las tools del MCP (`mcp_consultas`)."""

    def __init__(self, session: Session):
        self.session = session

    def guardar(self, fila: dict[str, Any]) -> McpConsulta:
        consulta = McpConsulta(**fila)
        self.session.add(consulta)
        return consulta

    def purgar(self, antes_de: datetime) -> int:
        """Borra las consultas anteriores a `antes_de`; devuelve cuántas."""
        resultado = self.session.execute(
            delete(McpConsulta).where(McpConsulta.creado_en < antes_de)
        )
        return resultado.rowcount or 0

    def resumen(self, desde: datetime) -> list:
        """Llamadas por día, origen y tool desde `desde` (día en hora de Jujuy).

        Cada fila trae `dia`, `origen`, `tool`, `llamadas`, `clientes`
        (identidades distintas), `errores` y `rechazos_limite`.
        """
        dia = func.date(func.timezone("America/Argentina/Jujuy", McpConsulta.creado_en))
        consulta = (
            select(
                dia.label("dia"),
                McpConsulta.origen,
                McpConsulta.tool,
                func.count().label("llamadas"),
                func.count(func.distinct(McpConsulta.identidad)).label("clientes"),
                func.count().filter(McpConsulta.error.is_(True)).label("errores"),
                func.count().filter(McpConsulta.error_msg == "limite").label("rechazos_limite"),
            )
            .where(McpConsulta.creado_en >= desde)
            .group_by(dia, McpConsulta.origen, McpConsulta.tool)
            .order_by(dia.desc(), McpConsulta.origen, McpConsulta.tool)
        )
        return list(self.session.execute(consulta))
