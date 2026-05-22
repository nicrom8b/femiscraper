"""hnsw_index_embedding

Revision ID: 0003
Revises: 0002
Create Date: 2026-05-22

Aplicar DESPUÉS de poblar embeddings reales para mejor rendimiento de construcción del índice.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE INDEX idx_noticias_embedding_hnsw
        ON noticias
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64);
    """)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_noticias_embedding_hnsw")
