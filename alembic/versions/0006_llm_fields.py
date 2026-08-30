"""llm_fields

Revision ID: 0006
Revises: 0005
Create Date: 2026-08-30 00:25:18.331144

Agrega columnas de auditoría de la capa 2 vía LLM: qué modelo extrajo los
campos (`llm_model`) y cuándo (`llm_fecha_extraccion`). Aditiva y reversible.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "noticias", sa.Column("llm_model", sa.String(length=100), nullable=True)
    )
    op.add_column(
        "noticias",
        sa.Column(
            "llm_fecha_extraccion", sa.DateTime(timezone=True), nullable=True
        ),
    )


def downgrade() -> None:
    op.drop_column("noticias", "llm_fecha_extraccion")
    op.drop_column("noticias", "llm_model")
