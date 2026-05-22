"""pgvector schema: agrega columnas de embedding, quita chroma_id/embeddings_ok

Revision ID: 0002
Revises: 0001
Create Date: 2026-05-22

EMBEDDING_DIM = 768  # placeholder intfloat/multilingual-e5-base; generar migración ALTER COLUMN si post-eval cambia el modelo
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

EMBEDDING_DIM = 768

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.drop_column("noticias", "chroma_id")
    op.drop_column("noticias", "embeddings_ok")

    op.add_column("noticias", sa.Column("embedding", Vector(EMBEDDING_DIM), nullable=True))
    op.add_column("noticias", sa.Column("embedding_model", sa.String(100), nullable=True))
    op.add_column("noticias", sa.Column("embedding_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("noticias", "embedding_at")
    op.drop_column("noticias", "embedding_model")
    op.drop_column("noticias", "embedding")

    op.add_column("noticias", sa.Column("embeddings_ok", sa.Boolean(), nullable=False, server_default="false"))
    op.add_column("noticias", sa.Column("chroma_id", sa.String(100), nullable=True))
    # La extensión vector se conserva (puede estar en uso por otras tablas)
