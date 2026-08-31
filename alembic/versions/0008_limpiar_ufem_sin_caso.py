"""limpiar_ufem_sin_caso

Revision ID: 0008
Revises: 0007
Create Date: 2026-08-30 15:50:00.000000

Limpieza de datos: borra los campos UFEM de las noticias cuyo `tipo_caso` no es
`femicidio` ni `tentativa`.

Motivo: el prompt siempre dijo que los campos UFEM se completan solo para un
caso concreto, pero el código no lo hacía cumplir. En la corrida de producción
del 2026-08-30 el modelo llenó el nombre de la víctima en 4 noticias que él
mismo había rechazado, y en 3 de ellas escribió "María" — un nombre que no
aparece en el texto de ninguna. Sobre las de `femicidio`, en cambio, los 35
nombres identificados figuran textualmente en la nota: la alucinación aparece
solo cuando se le deja completar campos de algo que no es un caso.

El invariante quedó cubierto en el código (batch y repository); esta migración
limpia lo que se escribió antes.

Irreversible por diseño: el downgrade no restaura los valores porque eran datos
inventados, no información perdida.
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_CAMPOS_UFEM = (
    "victimas",
    "agresores",
    "lugares",
    "vinculo",
    "modalidad",
    "lugar_tipo",
    "departamento",
    "municipio",
    "denuncias_previas",
    "victima_menor",
    "victima_adulta_mayor",
    "victima_trans",
    "victima_migrante",
    "victima_pueblo_orig",
    "victima_discapacidad",
)


def upgrade() -> None:
    sets = ", ".join(f"{c} = NULL" for c in _CAMPOS_UFEM)
    op.execute(
        f"""
        UPDATE noticias
           SET {sets},
               estado_judicial = 'sin_dato',
               contexto_femicida = 'sin_clasificar'
         WHERE tipo_caso IS NOT NULL
           AND tipo_caso NOT IN ('femicidio', 'tentativa')
        """
    )


def downgrade() -> None:
    # Los valores borrados eran datos que el modelo invento: no hay nada que
    # restaurar. La migracion es de limpieza y su reverso es un no-op.
    pass
