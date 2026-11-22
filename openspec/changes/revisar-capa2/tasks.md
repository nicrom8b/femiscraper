## 1. Datos

- [x] 1.1 Test: la migración marca `manual` a las notas con `llm_model IS NULL` y `tipo_caso` cargado, y `llm` al resto (test sobre la función de backfill usada por la migración)
- [x] 1.2 Migración `0012_revision_capa2`: `noticias.tipo_caso_origen` (CHECK `llm`/`manual`, default `llm`), tabla `revisiones_capa2`, backfill; downgrade que borra tabla y columna
- [x] 1.3 `models.py`: `Noticia.tipo_caso_origen` y modelo `RevisionCapa2`; `alembic check` en sync; upgrade/downgrade/upgrade local

## 2. Protección de lo manual

- [x] 2.1 Tests: `persistir_extraccion` no toca una nota manual sin `force`; con `force` la pisa y deja origen `llm`
- [x] 2.2 Tests: `resetear_extraccion_llm` no toca manuales (incluido un rechazo confirmado)
- [x] 2.3 Implementar en `repository.py`

## 3. Revisión

- [x] 3.1 Tests de `registrar_revision`: corregir duda, devolver rechazo, rechazar a mano, confirmar, validaciones (sin cambios ni fila si falla), valores anteriores guardados
- [x] 3.2 Tests de colas (orden y salida al revisar) y de `muestra_rechazos` (reproducible, cambia con la semilla, solo origen `llm`)
- [x] 3.3 Tests de indicadores: Clopper-Pearson 2/30 = [0,0082; 0,2207]; casos borde 0/n y n/n; la cola priorizada no entra en la tasa; matriz anterior × nuevo
- [x] 3.4 Tests de exportación: columnas del set dorado, última revisión por nota, se niega a escribir `dataset_tipo_caso.csv`
- [x] 3.5 Implementar `registrar_revision`, colas y muestra en `repository.py`; indicadores y exportación en `femiscraper/revision.py`

## 4. CLI

- [x] 4.1 Tests de `revisar-capa2`: `--help`, corregir imprime antes/después, `muestra_aleatoria` sin semilla sale con 1 sin escribir, confirmar sobre nota no rechazada sale con 1
- [x] 4.2 Implementar el subcomando en `main.py`

## 5. Cierre

- [x] 5.1 Suite completa verde (598), `ruff check`, `alembic check`, build de imágenes; verificado además que el código anterior (main) pasa 224 tests de storage, MCP, extraer y embeddings contra la base en `0012`
- [x] 5.2 Docs: `docs/capa2-llm.md` (set dorado v1 congelado, cómo revisar, cómo leer la tasa), `ARCHITECTURE.md` (modelo de datos, CU de corrección), `CLAUDE.md` (comandos)

## 6. Despliegue (requiere OK explícito de Jorge)

Orden inverso al de `eliminar-embedding-por-nota`: se agrega una columna, así que va primero la migración. El código viejo ignora la columna nueva y las notas que inserta toman el default `llm` del servidor; el código nuevo, en cambio, falla contra una base sin la columna.

- [x] 6.1 Backup: `backups/femiscraper_20261122_094923.dump` (54 MB; 65 MB el anterior, la diferencia son los vectores que eliminó la `0011`)
- [x] 6.2 Migración `0012` aplicada a las 09:50 con el código anterior corriendo (archivo copiado al contenedor del MCP), con `lock_timeout=5s`, sin esperas. Verificado: 74 `manual` (exactamente las de `llm_model IS NULL` con `tipo_caso`, incluida la 1076), 20.795 `llm`, 0 revisiones, conteos por tipo sin cambios; `search` con el código anterior ok
- [x] 6.3 `a2e922c` en el servidor, rebuild de `ingest-job` y `femiscraper-mcp`, MCP recreado con `--no-deps` y `chatbot-api-1` reiniciado. `revisar-capa2 indicadores` en producción: 246 dudas de 2.519 relevantes (9,8 %). `smoke.mjs` `ok: true` (4 fuentes); conexiones `idle`, sin transacciones abiertas
- [x] 6.4 Aviso a la sesión `mordor`
