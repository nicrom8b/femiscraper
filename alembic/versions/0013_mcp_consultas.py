"""mcp consultas

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-19 12:00:00.000000

Registro de las llamadas a las tools del MCP (change `mcp-publico`): una fila
por llamada, con su origen (`publico` por Caddy o `interno` desde el chatbot) y
la IP seudonimizada. Tabla nueva: el código anterior no la usa.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "0013"
down_revision: Union[str, None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "mcp_consultas",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("origen", sa.String(10), nullable=False),
        sa.Column("tool", sa.String(50), nullable=False),
        sa.Column(
            "argumentos", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'")
        ),
        sa.Column("n_resultados", sa.Integer(), nullable=True),
        sa.Column("duracion_ms", sa.Integer(), nullable=False),
        sa.Column("error", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("error_msg", sa.Text(), nullable=True),
        sa.Column("cliente", sa.String(100), nullable=True),
        sa.Column("sesion", sa.String(100), nullable=True),
        sa.Column("identidad", sa.String(16), nullable=True),
        sa.CheckConstraint("origen IN ('publico', 'interno')", name="ck_mcp_consultas_origen"),
    )
    op.create_index("idx_mcp_consultas_creado_en", "mcp_consultas", ["creado_en"])


def downgrade() -> None:
    op.drop_index("idx_mcp_consultas_creado_en", table_name="mcp_consultas")
    op.drop_table("mcp_consultas")
