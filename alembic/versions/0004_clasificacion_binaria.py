"""clasificacion_binaria

Revision ID: 0004
Revises: 0003
Create Date: 2026-08-12

Reformula la clasificación a esquema binario de relevancia temática
(decisión 2026-06-15 con la Dra. Gómez, spec: vault F3b §8.4):

- `clasificacion_enum`: {femicidio, tentativa, irrelevante, sin_clasificar}
  → {relevante, irrelevante, sin_clasificar}. Postgres no permite borrar
  valores de un enum in-place → se recrea el tipo con USING.
- Nueva capa 2: columna `tipo_caso` (femicidio/tentativa/contexto, nullable)
  que preserva la granularidad del esquema ternario original.

Post-migración: poblar `tipo_caso` desde dataset_labels_binario.csv y correr
`classify` con el modelo binario (models/classifier.joblib, umbral 0.45).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1) Recrear clasificacion_enum a binario, remapeando filas existentes
    op.execute("ALTER TYPE clasificacion_enum RENAME TO clasificacion_enum_old")
    op.execute(
        "CREATE TYPE clasificacion_enum AS ENUM "
        "('relevante', 'irrelevante', 'sin_clasificar')"
    )
    op.execute("""
        ALTER TABLE noticias
            ALTER COLUMN clasificacion DROP DEFAULT,
            ALTER COLUMN clasificacion TYPE clasificacion_enum
            USING (CASE clasificacion::text
                       WHEN 'femicidio'   THEN 'relevante'
                       WHEN 'tentativa'   THEN 'relevante'
                       WHEN 'irrelevante' THEN 'irrelevante'
                       ELSE 'sin_clasificar'
                   END::clasificacion_enum)
    """)
    op.execute(
        "ALTER TABLE noticias "
        "ALTER COLUMN clasificacion SET DEFAULT 'sin_clasificar'"
    )
    op.execute("DROP TYPE clasificacion_enum_old")

    # 2) Nueva capa 2: tipo_caso
    op.execute(
        "CREATE TYPE tipo_caso_enum AS ENUM "
        "('femicidio', 'tentativa', 'contexto')"
    )
    op.add_column(
        "noticias",
        sa.Column(
            "tipo_caso",
            sa.Enum(
                "femicidio",
                "tentativa",
                "contexto",
                name="tipo_caso_enum",
                create_type=False,
            ),
            nullable=True,
        ),
    )


def downgrade() -> None:
    # No reversible 1:1 — 'relevante' no puede volver a femicidio/tentativa
    # automáticamente (esa info vive en tipo_caso). Se deja en sin_clasificar.
    op.drop_column("noticias", "tipo_caso")
    op.execute("DROP TYPE tipo_caso_enum")

    op.execute("ALTER TYPE clasificacion_enum RENAME TO clasificacion_enum_old")
    op.execute(
        "CREATE TYPE clasificacion_enum AS ENUM "
        "('femicidio', 'tentativa', 'irrelevante', 'sin_clasificar')"
    )
    op.execute("""
        ALTER TABLE noticias
            ALTER COLUMN clasificacion DROP DEFAULT,
            ALTER COLUMN clasificacion TYPE clasificacion_enum
            USING (CASE clasificacion::text
                       WHEN 'irrelevante' THEN 'irrelevante'
                       ELSE 'sin_clasificar'
                   END::clasificacion_enum)
    """)
    op.execute(
        "ALTER TABLE noticias "
        "ALTER COLUMN clasificacion SET DEFAULT 'sin_clasificar'"
    )
    op.execute("DROP TYPE clasificacion_enum_old")
