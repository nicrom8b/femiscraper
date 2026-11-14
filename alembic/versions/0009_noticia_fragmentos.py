"""noticia_fragmentos

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-14

Un vector por fragmento de nota (indexado de la nota completa). No toca los
datos de `noticias`: `noticias.embedding` se conserva para poder volver atrás.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE noticia_fragmentos (
            id BIGSERIAL PRIMARY KEY,
            noticia_id BIGINT NOT NULL REFERENCES noticias(id) ON DELETE CASCADE,
            orden SMALLINT NOT NULL,
            texto TEXT NOT NULL,
            embedding vector(768) NOT NULL,
            embedding_model VARCHAR(100) NOT NULL,
            CONSTRAINT uq_noticia_fragmentos_noticia_orden UNIQUE (noticia_id, orden)
        );
    """)
    op.execute("CREATE INDEX idx_noticia_fragmentos_noticia ON noticia_fragmentos (noticia_id);")
    op.execute("""
        CREATE INDEX idx_noticia_fragmentos_embedding_hnsw
        ON noticia_fragmentos
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS noticia_fragmentos;")
