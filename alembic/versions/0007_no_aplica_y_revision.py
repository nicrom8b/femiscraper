"""no_aplica_y_revision

Revision ID: 0007
Revises: 0006
Create Date: 2026-08-30 03:50:00.000000

Separa los dos motivos por los que la capa 2 dejaba `tipo_caso` en NULL:

- `no_aplica` (valor nuevo del enum): el modelo afirma con confianza que la
  noticia no trata violencia de género contra mujeres. Es un falso positivo de
  la capa 1, no una duda.
- `requiere_revision` (columna nueva): el modelo dudó. `tipo_caso` sigue NULL y
  la noticia queda para revisión manual.

Antes ambos casos eran indistinguibles (`tipo_caso IS NULL`), lo que además
hacía que las ya procesadas volvieran a la cola en cada corrida.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # PG >= 12 admite ADD VALUE dentro de una transacción mientras el valor
    # nuevo no se use en la misma transacción (acá solo se declara).
    op.execute("ALTER TYPE tipo_caso_enum ADD VALUE IF NOT EXISTS 'no_aplica'")
    op.add_column(
        "noticias", sa.Column("requiere_revision", sa.Boolean(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("noticias", "requiere_revision")
    # Postgres no permite quitar un valor de un enum: se recrea el tipo. Las
    # filas en `no_aplica` vuelven a NULL (el estado previo a esta migración).
    op.execute("UPDATE noticias SET tipo_caso = NULL WHERE tipo_caso = 'no_aplica'")
    op.execute("ALTER TYPE tipo_caso_enum RENAME TO tipo_caso_enum_old")
    op.execute(
        "CREATE TYPE tipo_caso_enum AS ENUM ('femicidio', 'tentativa', 'contexto')"
    )
    op.execute(
        "ALTER TABLE noticias ALTER COLUMN tipo_caso "
        "TYPE tipo_caso_enum USING tipo_caso::text::tipo_caso_enum"
    )
    op.execute("DROP TYPE tipo_caso_enum_old")
