"""score_tipo_caso

Revision ID: 0005
Revises: 0004
Create Date: 2026-08-25 21:40:30.731575

Agrega la columna `score_tipo_caso` (Float nullable) a la tabla noticias,
registra la probabilidad máxima del sub-clasificador de la capa 2
`tipo_caso`, tanto si la noticia recibió etiqueta como si se abstuvo.

Migración aditiva y reversible, análoga a `score_clasificacion`.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "noticias", sa.Column("score_tipo_caso", sa.Float(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("noticias", "score_tipo_caso")
