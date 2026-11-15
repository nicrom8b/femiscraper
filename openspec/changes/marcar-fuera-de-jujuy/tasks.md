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

- [ ] 5.1 Fusionar a `main`, desplegar en el servidor, aplicar la migración `0010`, recrear el MCP con `--no-deps` y reiniciar `chatbot-api-1`
- [ ] 5.2 Backup con `scripts/backup_db.sh`
- [ ] 5.3 Probar `jurisdiccion --limit 20` y revisar los resultados a mano
- [ ] 5.4 Reproceso completo y verificación: distribución, coherencia con `departamento`, clasificaciones y fragmentos sin cambios
- [ ] 5.5 Prueba de humo del MCP y avisar a la sesión de la landing
