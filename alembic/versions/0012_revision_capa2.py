"""revision capa2

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-22 10:30:00.000000

Corrección humana de la capa 2 (cambio `revisar-capa2`, fase 1):

- `noticias.tipo_caso_origen` (`llm` | `manual`): de dónde sale el `tipo_caso`
  vigente. Hasta acá lo manual se reconocía solo por `llm_model IS NULL`; el
  backfill hace explícita esa convención sin cambiar qué cuenta como manual.
- `revisiones_capa2`: una fila por revisión, con el estado anterior de la nota
  y el origen de la revisión (muestra aleatoria, cola priorizada o puntual).

Se agrega con default del servidor: el código anterior, que no conoce la
columna, sigue funcionando y sus inserciones quedan como `llm`.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0012"
down_revision: Union[str, None] = "0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BACKFILL_SQL = (
    "UPDATE noticias SET tipo_caso_origen = 'manual' "
    "WHERE llm_model IS NULL AND tipo_caso IS NOT NULL"
)


def upgrade() -> None:
    op.add_column(
        "noticias",
        sa.Column(
            "tipo_caso_origen", sa.String(10), nullable=False, server_default="llm"
        ),
    )
    op.create_check_constraint(
        "ck_noticias_tipo_caso_origen", "noticias", "tipo_caso_origen IN ('llm', 'manual')"
    )
    op.execute(BACKFILL_SQL)
    op.create_table(
        "revisiones_capa2",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "noticia_id",
            sa.BigInteger(),
            sa.ForeignKey("noticias.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("accion", sa.String(20), nullable=False),
        sa.Column("origen", sa.String(20), nullable=False),
        sa.Column("semilla", sa.Integer(), nullable=True),
        sa.Column("clasificacion_anterior", sa.String(20), nullable=True),
        sa.Column("tipo_caso_anterior", sa.String(20), nullable=True),
        sa.Column("fuera_de_jujuy_anterior", sa.Boolean(), nullable=True),
        sa.Column("llm_model_anterior", sa.String(100), nullable=True),
        sa.Column("score_tipo_caso_anterior", sa.Float(), nullable=True),
        sa.Column("requiere_revision_anterior", sa.Boolean(), nullable=True),
        sa.Column("clasificacion_nueva", sa.String(20), nullable=False),
        sa.Column("tipo_caso_nuevo", sa.String(20), nullable=True),
        sa.Column("fuera_de_jujuy_nuevo", sa.Boolean(), nullable=True),
        sa.Column("revisado_por", sa.Text(), nullable=False),
        sa.Column("nota", sa.Text(), nullable=True),
        sa.Column(
            "revisado_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("accion IN ('corregir', 'confirmar')", name="ck_revisiones_accion"),
        sa.CheckConstraint(
            "origen IN ('muestra_aleatoria', 'cola_priorizada', 'puntual')",
            name="ck_revisiones_origen",
        ),
        sa.CheckConstraint(
            "origen <> 'muestra_aleatoria' OR semilla IS NOT NULL",
            name="ck_revisiones_semilla",
        ),
    )
    op.create_index("idx_revisiones_capa2_noticia", "revisiones_capa2", ["noticia_id"])


def downgrade() -> None:
    op.drop_index("idx_revisiones_capa2_noticia", table_name="revisiones_capa2")
    op.drop_table("revisiones_capa2")
    op.drop_constraint("ck_noticias_tipo_caso_origen", "noticias", type_="check")
    op.drop_column("noticias", "tipo_caso_origen")
