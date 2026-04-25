"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-04-25

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TYPE clasificacion_enum AS ENUM (
            'femicidio', 'tentativa', 'irrelevante', 'sin_clasificar'
        )
        """
    )
    op.execute(
        """
        CREATE TYPE contexto_femicida_enum AS ENUM (
            'intimo_familiar', 'sexual', 'criminalidad_organizada',
            'travesticidio', 'otro', 'sin_clasificar'
        )
        """
    )
    op.execute(
        """
        CREATE TYPE estado_judicial_enum AS ENUM (
            'en_investigacion', 'imputado', 'procesado',
            'condenado', 'sobreseido', 'sin_dato'
        )
        """
    )

    op.create_table(
        "noticias",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("url", sa.String(512), nullable=False),
        sa.Column("fuente", sa.String(100), nullable=False),
        sa.Column("titulo", sa.String(512), nullable=False),
        sa.Column("contenido", sa.Text(), nullable=False),
        sa.Column("contenido_crudo", sa.Text(), nullable=True),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column(
            "fecha_scraping",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
        sa.Column(
            "clasificacion",
            postgresql.ENUM(
                "femicidio",
                "tentativa",
                "irrelevante",
                "sin_clasificar",
                name="clasificacion_enum",
                create_type=False,
            ),
            nullable=False,
            server_default="sin_clasificar",
        ),
        sa.Column("score_clasificacion", sa.Float(), nullable=True),
        sa.Column("victimas", postgresql.JSONB(), nullable=True),
        sa.Column("agresores", postgresql.JSONB(), nullable=True),
        sa.Column("lugares", postgresql.JSONB(), nullable=True),
        sa.Column(
            "contexto_femicida",
            postgresql.ENUM(
                "intimo_familiar",
                "sexual",
                "criminalidad_organizada",
                "travesticidio",
                "otro",
                "sin_clasificar",
                name="contexto_femicida_enum",
                create_type=False,
            ),
            nullable=False,
            server_default="sin_clasificar",
        ),
        sa.Column("vinculo", sa.String(100), nullable=True),
        sa.Column("modalidad", sa.String(100), nullable=True),
        sa.Column("lugar_tipo", sa.String(100), nullable=True),
        sa.Column("departamento", sa.String(100), nullable=True),
        sa.Column("municipio", sa.String(100), nullable=True),
        sa.Column("denuncias_previas", sa.Boolean(), nullable=True),
        sa.Column(
            "estado_judicial",
            postgresql.ENUM(
                "en_investigacion",
                "imputado",
                "procesado",
                "condenado",
                "sobreseido",
                "sin_dato",
                name="estado_judicial_enum",
                create_type=False,
            ),
            nullable=False,
            server_default="sin_dato",
        ),
        sa.Column("victima_menor", sa.Boolean(), nullable=True),
        sa.Column("victima_adulta_mayor", sa.Boolean(), nullable=True),
        sa.Column("victima_trans", sa.Boolean(), nullable=True),
        sa.Column("victima_migrante", sa.Boolean(), nullable=True),
        sa.Column("victima_pueblo_orig", sa.Boolean(), nullable=True),
        sa.Column("victima_discapacidad", sa.Boolean(), nullable=True),
        sa.Column("chroma_id", sa.String(100), nullable=True),
        sa.Column(
            "embeddings_ok", sa.Boolean(), nullable=False, server_default="false"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("url"),
    )

    op.create_index("idx_fecha", "noticias", ["fecha"])
    op.create_index("idx_clasificacion", "noticias", ["clasificacion"])
    op.create_index("idx_fuente", "noticias", ["fuente"])
    op.create_index("idx_departamento", "noticias", ["departamento"])
    op.create_index(
        "idx_victimas_gin",
        "noticias",
        ["victimas"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_table("noticias")
    op.execute("DROP TYPE clasificacion_enum")
    op.execute("DROP TYPE contexto_femicida_enum")
    op.execute("DROP TYPE estado_judicial_enum")
