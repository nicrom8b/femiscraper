from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, relationship

from femiscraper.config import settings


class Base(DeclarativeBase):
    pass


class Noticia(Base):
    __tablename__ = "noticias"

    # Identidad
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    url = Column(String(512), unique=True, nullable=False)
    fuente = Column(String(100), nullable=False)

    # Contenido (F2)
    titulo = Column(String(512), nullable=False)
    contenido = Column(Text, nullable=False)
    contenido_crudo = Column(Text, nullable=True)
    fecha = Column(Date, nullable=False)
    fecha_scraping = Column(DateTime(timezone=True), server_default=func.now())

    # Clasificación (F3) — esquema binario de relevancia temática (migración 0004)
    clasificacion = Column(
        SAEnum(
            "relevante",
            "irrelevante",
            "sin_clasificar",
            name="clasificacion_enum",
        ),
        nullable=False,
        default="sin_clasificar",
    )
    score_clasificacion = Column(Float, nullable=True)
    # Capa 2: granularidad del esquema ternario original (nullable)
    tipo_caso = Column(
        SAEnum(
            "femicidio",
            "tentativa",
            "contexto",
            # rechazo explícito del LLM: no es violencia de género (migración 0007)
            "no_aplica",
            name="tipo_caso_enum",
        ),
        nullable=True,
    )
    score_tipo_caso = Column(Float, nullable=True)
    # Duda del LLM: `tipo_caso` queda NULL y la noticia va a revisión manual
    requiere_revision = Column(Boolean, nullable=True)
    # De dónde sale el `tipo_caso` vigente: `llm` (capa 2) o `manual`
    # (corrección humana, que la capa 2 no pisa sin `--force`). Migración 0012.
    tipo_caso_origen = Column(String(10), nullable=False, default="llm", server_default="llm")

    # Entidades NER (F3)
    victimas = Column(JSONB, nullable=True)
    agresores = Column(JSONB, nullable=True)
    lugares = Column(JSONB, nullable=True)

    # Contexto femicida (F3)
    contexto_femicida = Column(
        SAEnum(
            "intimo_familiar",
            "sexual",
            "criminalidad_organizada",
            "travesticidio",
            "otro",
            "sin_clasificar",
            name="contexto_femicida_enum",
        ),
        nullable=False,
        default="sin_clasificar",
    )
    vinculo = Column(String(100), nullable=True)
    modalidad = Column(String(100), nullable=True)
    lugar_tipo = Column(String(100), nullable=True)
    departamento = Column(String(100), nullable=True)
    municipio = Column(String(100), nullable=True)
    # Jurisdicción del hecho que cubre la nota: True = ocurrió fuera de la
    # provincia, False = en Jujuy, NULL = sin determinar (no evaluada, o el
    # texto no permite ubicarlo). NULL nunca se trata como "fuera".
    fuera_de_jujuy = Column(Boolean, nullable=True)
    denuncias_previas = Column(Boolean, nullable=True)
    estado_judicial = Column(
        SAEnum(
            "en_investigacion",
            "imputado",
            "procesado",
            "condenado",
            "sobreseido",
            "sin_dato",
            name="estado_judicial_enum",
        ),
        nullable=False,
        default="sin_dato",
    )

    # Interseccionalidad (F3)
    victima_menor = Column(Boolean, nullable=True)
    victima_adulta_mayor = Column(Boolean, nullable=True)
    victima_trans = Column(Boolean, nullable=True)
    victima_migrante = Column(Boolean, nullable=True)
    victima_pueblo_orig = Column(Boolean, nullable=True)
    victima_discapacidad = Column(Boolean, nullable=True)

    # Capa 2 vía LLM (auditoría de extracción)
    llm_model = Column(String(100), nullable=True)
    llm_fecha_extraccion = Column(DateTime(timezone=True), nullable=True)

    # Estado de indexado: la nota está en el índice (sus vectores viven en
    # `noticia_fragmentos`) cuando `embedding_at` no es NULL.
    embedding_model = Column(String(100), nullable=True)
    embedding_at = Column(DateTime(timezone=True), nullable=True)

    fragmentos = relationship(
        "NoticiaFragmento",
        back_populates="noticia",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="NoticiaFragmento.orden",
    )

    __table_args__ = (
        Index("idx_fecha", "fecha"),
        Index("idx_clasificacion", "clasificacion"),
        Index("idx_fuente", "fuente"),
        Index("idx_departamento", "departamento"),
        Index("idx_victimas_gin", "victimas", postgresql_using="gin"),
        CheckConstraint(
            "tipo_caso_origen IN ('llm', 'manual')", name="ck_noticias_tipo_caso_origen"
        ),
    )


class NoticiaFragmento(Base):
    """Un fragmento de una nota con su vector. El índice semántico vive acá."""

    __tablename__ = "noticia_fragmentos"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    noticia_id = Column(
        BigInteger, ForeignKey("noticias.id", ondelete="CASCADE"), nullable=False
    )
    orden = Column(SmallInteger, nullable=False)
    # Fragmento sin el título ni el prefijo del modelo
    texto = Column(Text, nullable=False)
    embedding = Column(Vector(settings.EMBEDDING_DIM), nullable=False)
    embedding_model = Column(String(100), nullable=False)

    noticia = relationship("Noticia", back_populates="fragmentos")

    __table_args__ = (
        UniqueConstraint("noticia_id", "orden", name="uq_noticia_fragmentos_noticia_orden"),
        Index("idx_noticia_fragmentos_noticia", "noticia_id"),
        Index(
            "idx_noticia_fragmentos_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_with={"m": 16, "ef_construction": 64},
        ),
    )


class RevisionCapa2(Base):
    """Una revisión humana de la capa 2, con el estado anterior de la nota.

    Solo se agregan filas. El estado anterior permite contar una corrección
    como error del modelo; el `origen` separa la muestra aleatoria (tasa sin
    sesgo) de la cola priorizada.
    """

    __tablename__ = "revisiones_capa2"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    noticia_id = Column(
        BigInteger, ForeignKey("noticias.id", ondelete="CASCADE"), nullable=False
    )
    accion = Column(String(20), nullable=False)
    origen = Column(String(20), nullable=False)
    semilla = Column(Integer, nullable=True)
    clasificacion_anterior = Column(String(20), nullable=True)
    tipo_caso_anterior = Column(String(20), nullable=True)
    fuera_de_jujuy_anterior = Column(Boolean, nullable=True)
    llm_model_anterior = Column(String(100), nullable=True)
    score_tipo_caso_anterior = Column(Float, nullable=True)
    requiere_revision_anterior = Column(Boolean, nullable=True)
    clasificacion_nueva = Column(String(20), nullable=False)
    tipo_caso_nuevo = Column(String(20), nullable=True)
    fuera_de_jujuy_nuevo = Column(Boolean, nullable=True)
    revisado_por = Column(Text, nullable=False)
    nota = Column(Text, nullable=True)
    revisado_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        Index("idx_revisiones_capa2_noticia", "noticia_id"),
        CheckConstraint("accion IN ('corregir', 'confirmar')", name="ck_revisiones_accion"),
        CheckConstraint(
            "origen IN ('muestra_aleatoria', 'cola_priorizada', 'puntual')",
            name="ck_revisiones_origen",
        ),
        CheckConstraint(
            "origen <> 'muestra_aleatoria' OR semilla IS NOT NULL",
            name="ck_revisiones_semilla",
        ),
    )


class McpConsulta(Base):
    """Una llamada a una tool del servidor MCP (change `mcp-publico`).

    `origen` separa el acceso público (por Caddy, con límite) del chatbot
    (red interna). `identidad` es la IP seudonimizada con una sal diaria; la IP
    nunca se guarda. Se purga a los `MCP_RETENCION_DIAS` días.
    """

    __tablename__ = "mcp_consultas"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    creado_en = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    origen = Column(String(10), nullable=False)
    tool = Column(String(50), nullable=False)
    argumentos = Column(JSONB, nullable=False, server_default="{}")
    n_resultados = Column(Integer, nullable=True)
    duracion_ms = Column(Integer, nullable=False)
    error = Column(Boolean, nullable=False, server_default="false")
    error_msg = Column(Text, nullable=True)
    cliente = Column(String(100), nullable=True)
    sesion = Column(String(100), nullable=True)
    identidad = Column(String(16), nullable=True)

    __table_args__ = (
        Index("idx_mcp_consultas_creado_en", "creado_en"),
        CheckConstraint("origen IN ('publico', 'interno')", name="ck_mcp_consultas_origen"),
    )
