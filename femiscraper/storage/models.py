from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Index,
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

    # Embedding (F4)
    embedding = Column(Vector(settings.EMBEDDING_DIM), nullable=True)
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
        Index(
            "idx_noticias_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_with={"m": 16, "ef_construction": 64},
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
