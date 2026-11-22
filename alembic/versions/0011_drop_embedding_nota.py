"""drop embedding por nota

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-22 09:00:00.000000

Elimina el vector único por nota (`noticias.embedding`) y su índice HNSW. Desde
el 2026-11-14 el índice semántico vive en `noticia_fragmentos`; la columna ya no
se escribía ni se consultaba en producción.

El downgrade recrea la columna y el índice **vacíos**: los vectores borrados no
vuelven. Para recuperarlos hace falta el backup previo o `embed --reindexar`
con el código anterior a este cambio.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector


# revision identifiers, used by Alembic.
revision: str = "0011"
down_revision: Union[str, None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

EMBEDDING_DIM = 768


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_noticias_embedding_hnsw")
    op.drop_column("noticias", "embedding")


def downgrade() -> None:
    op.add_column("noticias", sa.Column("embedding", Vector(EMBEDDING_DIM), nullable=True))
    op.execute("""
        CREATE INDEX idx_noticias_embedding_hnsw
        ON noticias
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64);
    """)
