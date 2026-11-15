## 1. Base de datos y modelo

- [x] 1.1 Agregar `fuera_de_jujuy` al modelo `Noticia` y la migración `0010`
- [x] 1.2 `persistir_extraccion` guarda el campo para los tres tipos y lo deja en NULL en `no_aplica` y abstenciones; `resetear_extraccion_llm` lo limpia
- [x] 1.3 Repositorio: cola de pendientes de jurisdicción, escritura de la columna y filtro `fuera_de_jujuy` en listado, conteo y búsqueda por similitud; agregado por jurisdicción

## 2. Capa 2

- [x] 2.1 `ResultadoExtraccion.fuera_de_jujuy` y paso del valor en `extraer_pendientes`
- [x] 2.2 Prompt UFEM: definición del campo, sin «dejalo igual», ejemplo JSON
- [x] 2.3 Prompt corto `data/prompt_jurisdiccion.md` y método `ExtractorLLM.ubicar`
- [x] 2.4 Batch de reproceso con hilos y commits parciales, y comando `jurisdiccion`

## 3. Servidor MCP

- [x] 3.1 `fuera_de_jujuy` en `NoticiaSnippet` y en `RAGFilters`
- [x] 3.2 Filtro en `buscar_noticias` y `listar_por_filtros`, con descripciones
- [x] 3.3 Distribución por jurisdicción en `estadisticas`

## 4. Pruebas y documentación

- [x] 4.1 Tests de esquema, persistencia, filtros, reproceso, CLI y MCP
- [x] 4.2 Suite completa y `ruff` en la Mac
- [x] 4.3 Actualizar `docs/capa2-llm.md`, `CLAUDE.md` y `ARCHITECTURE.md`

## 5. Despliegue y reproceso

- [x] 5.1 Fusionar a `main`, desplegar en el servidor, aplicar la migración `0010`, recrear el MCP con `--no-deps` y reiniciar `chatbot-api-1` (2026-11-15, commit `1401f27`; Postgres sin recrear)
- [x] 5.2 Backup con `scripts/backup_db.sh` (`backups/femiscraper_20261115_080030.dump`, 64 MB)
- [x] 5.3 Probar `jurisdiccion --limit 20` y revisar los resultados a mano (13 fuera, 5 en Jujuy, 2 sin determinar, 0 errores; las 20 marcas son correctas)
- [x] 5.4 Reproceso completo y verificación (2026-11-15, 34 minutos, 4 hilos, 0 errores, carga máxima 0,33 y 44 °C). De las 2.487 notas relevantes con tipo: 868 fuera de Jujuy (34,9 %), 1.463 en Jujuy y 156 sin determinar. Por tipo: `femicidio` 430 de 890 fuera (48,3 %), `tentativa` 34 de 266, `contexto` 404 de 1.331. Coherencia con `departamento`: de 586 notas con un departamento jujeño canónico, 584 quedaron en Jujuy (las otras 2 son correctas: cubren un choque en Santiago del Estero y una marcha en Chaco); de 80 notas con departamentos de otras provincias, 80 quedaron fuera. Sin cambios en la clasificación (1.331 / 890 / 266 / 7 sin tipo), ni en el índice (6.043 fragmentos de 2.494 notas); ninguna nota irrelevante o sin tipo tiene marca
- [x] 5.5 Prueba de humo del MCP (el parámetro figura en `buscar_noticias` y `listar_por_filtros`; `false` devuelve las de Jujuy y las indeterminadas, `true` solo las de otras provincias; `estadisticas` informa `por_jurisdiccion`) y aviso a la sesión de la landing
- [x] 5.6 Repetir la evaluación contra las 73 doradas guardando el detalle por nota. Segunda corrida: F1 macro 0,914, cobertura 1,000, sin abstenciones ni errores. Los cinco errores de la v5 se repiten idénticos en las dos corridas; la abstención de la primera no se repitió (variación del modelo). Una sola nota es inestable (la 65, de trata de personas, `contexto`): error de tokens en la primera corrida y `tentativa` en la segunda. No se ajustó el prompt: con una nota y un cambio simultáneo de versión del modelo (v4 a v4.1) no se puede atribuir al prompt
