## Why

El criterio validado con la co-directora el 12/10 excluye del observatorio los hechos ocurridos fuera de Jujuy, pero ninguna de las dos capas de clasificación evalúa la jurisdicción y el prompt de la capa 2 pide lo contrario («dejalo igual»). El resultado es un corpus donde conviven notas de Jujuy y de otras provincias sin nada que las distinga: al 15 de noviembre de 2026, de las 774 notas de femicidio o tentativa con departamento extraído, 149 (19 %) corresponden a otra provincia, y el chat ya contó un caso externo como local (informe, sección 5.7). El 15 de noviembre se decidió cambiar el tratamiento: las notas de otras provincias se conservan y se marcan, y cada consumidor decide si las muestra o las filtra.

## What Changes

- Columna nueva `noticias.fuera_de_jujuy`, booleano que admite NULL, creada por migración Alembic.
- La capa 2 completa el campo en la misma llamada que el `tipo_caso`, para toda nota `femicidio`, `tentativa` o `contexto`: `true` si el hecho que cubre la nota ocurrió fuera de la provincia, `false` si ocurrió en Jujuy, `null` si el texto no permite determinarlo.
- El prompt UFEM deja de pedir «dejalo igual» y define el campo. Cuenta el lugar del hecho, no el del juicio ni el de la víctima.
- Comando nuevo `jurisdiccion` para completar el campo en las notas ya extraídas, con una llamada corta al LLM que no toca `tipo_caso` ni los campos UFEM.
- Servidor MCP: `fuera_de_jujuy` aparece en cada nota devuelta; `buscar_noticias` y `listar_por_filtros` aceptan un filtro `fuera_de_jujuy`; `estadisticas` informa la distribución.
- Criterio para lo indeterminado: `null` no se trata como «fuera». El filtro que excluye otras provincias conserva las notas en `null`.

## Capabilities

### New Capabilities
- `jurisdiccion-nota`: marca de jurisdicción de una nota (columna, extracción, reproceso y exposición en el servidor MCP).

### Modified Capabilities
<!-- Los specs de la capa 2 y del servidor MCP no están sincronizados en openspec/specs; el comportamiento nuevo queda completo en `jurisdiccion-nota`. -->

## Impact

- **Código**: `femiscraper/llm/schemas.py`, `femiscraper/llm/extractor.py`, `femiscraper/llm/batch.py`, `femiscraper/llm/prompt.py`, `femiscraper/storage/models.py`, `femiscraper/storage/repository.py`, `femiscraper/rag/` (filtros), `femiscraper/mcp_server/schemas.py`, `femiscraper/mcp_server/server.py`, `femiscraper/main.py`, `data/prompt_ufem.md`, `data/prompt_jurisdiccion.md` (nuevo), migración `0010`.
- **Base de datos**: una columna nueva, sin cambios destructivos.
- **Reproceso**: una llamada corta al LLM por cada nota relevante ya extraída (unas 2.500). No cambia `tipo_caso`, ni los campos UFEM, ni el índice.
- **Chatbot**: sin cambios de código; ve el campo y el filtro por las descripciones de las tools. Hay que reiniciar `chatbot-api-1` tras recrear el MCP.
- **Landing**: `scripts/export-noticias.py` pasa a leer `fuera_de_jujuy` para la marca «(otra provincia)».
- **Informe del TF**: cambian la sección 3.5, la limitación de jurisdicción (6.4), la regla 2 del Anexo A y el prompt del Anexo F. El cambio de criterio queda pendiente de confirmación con la co-directora.
