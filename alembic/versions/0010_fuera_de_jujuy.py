"""fuera_de_jujuy

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-15 08:30:00.000000

Marca de jurisdicción de la nota. Las notas sobre hechos de otras provincias
se conservan en el corpus y se marcan, en lugar de excluirse:

- TRUE: el hecho que cubre la nota ocurrió fuera de la provincia de Jujuy.
- FALSE: ocurrió en Jujuy.
- NULL: sin determinar (la nota no fue evaluada o el texto no permite ubicarlo).

La completa la capa 2; las notas ya extraídas se completan con el comando
`jurisdiccion`.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0010"
down_revision: Union[str, None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "noticias", sa.Column("fuera_de_jujuy", sa.Boolean(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("noticias", "fuera_de_jujuy")
