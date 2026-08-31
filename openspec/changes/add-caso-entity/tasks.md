# Tasks — add-caso-entity

## 1. Migración y esquema

- [ ] 1.1 Migración `0009_caso_entity`: `CREATE EXTENSION IF NOT EXISTS unaccent` y `pg_trgm`; columna `noticias.caso_id` (Integer, nullable, indexada); tabla `casos_merge_manual` (`id`, `clave_a`, `clave_b`, `accion` enum `{unir, separar}`, `motivo` text, `creado_en` timestamptz). Verificar `alembic check` en sync y downgrade/upgrade
- [ ] 1.2 Test en `tests/storage/test_caso_schema.py`: `caso_id` nullable por default; la tabla `casos_merge_manual` acepta un merge y rechaza `accion` fuera del enum
- [ ] 1.3 Test: las extensiones quedan disponibles (`SELECT unaccent('Mamaní')` devuelve `Mamani`)

## 2. Normalización de nombres

- [ ] 2.1 Test en `tests/casos/test_normalizacion.py`: `normalizar("Daniela Aracelí Mamaní")` == `normalizar("daniela araceli mamani")`
- [ ] 2.2 Test: las partículas se tratan de forma estable — `normalizar("Brenda del Castillo")` == `normalizar("Brenda Del Castillo")`
- [ ] 2.3 Test: `tokens()` devuelve el conjunto de tokens significativos, sin partículas
- [ ] 2.4 Test: `normalizar("sin identificar")` devuelve el centinela de no-identificada, y nunca matchea con otro nombre (ni consigo mismo)
- [ ] 2.5 Implementar `femiscraper/casos/normalizacion.py`
- [ ] 2.6 Correr — verdes

## 3. Separación de nombres multivíctima

- [ ] 3.1 Test: `separar_nombres("Lara Gutiérrez, Morena Verdi y Brenda del Castillo")` devuelve los 3 nombres
- [ ] 3.2 Test: `separar_nombres("Cassandre Bouvier y Houria Moumni")` devuelve 2
- [ ] 3.3 Test: un nombre simple devuelve una lista de 1 (no rompe el caso común)
- [ ] 3.4 Test: `separar_nombres("Brenda Del Castillo, Morena, Lara Gutiérrez")` devuelve 3 aunque uno esté truncado
- [ ] 3.5 Implementar y correr — verdes

## 4. Schema de extracción en plural

- [ ] 4.1 Test en `tests/llm/test_schemas.py`: `ResultadoExtraccion` acepta `victimas: [{nombre, edad}, {nombre, edad}]` y rechaza el campo `victima` singular
- [ ] 4.2 Test: `victimas: []` es válido (caso sin víctima identificada)
- [ ] 4.3 Cambiar `femiscraper/llm/schemas.py` a `victimas: list[VictimaExtraida]`; actualizar `femiscraper/llm/batch.py` para persistir la lista completa
- [ ] 4.4 Actualizar `data/prompt_ufem.md`: una entrada por víctima, con ejemplo multivíctima explícito en el formato de salida
- [ ] 4.5 Test de prompt: el ejemplo de salida contiene un array `victimas`
- [ ] 4.6 Suite completa verde

## 5. Resolución de casos

- [ ] 5.1 Test en `tests/casos/test_resolucion.py`: dos notas con el mismo conjunto de víctimas reciben el mismo `caso_id`
- [ ] 5.2 Test (regla 2, subconjunto): *Tamara Fierro* y *Tamara Soledad Fierro* → un caso
- [ ] 5.3 Test (regla 3, trigramas): *Morena Verri* y *Morena Verdi* → un caso
- [ ] 5.4 Test (conjunto): las 5 permutaciones del triple femicidio → **un** caso con 3 víctimas
- [ ] 5.5 Test: una nota que menciona 1 de las 3 víctimas cae en el mismo caso
- [ ] 5.6 Test: dos notas con víctima "sin identificar" reciben `caso_id` **distinto** (no se agrupan por ignorancia)
- [ ] 5.7 Test: cada asignación registra la regla que la produjo (`igualdad` / `subconjunto` / `trigramas`)
- [ ] 5.8 Test: un `separar` en `casos_merge_manual` impide un merge que el algoritmo haría
- [ ] 5.9 Test: un `unir` en `casos_merge_manual` fuerza un merge que el algoritmo no haría
- [ ] 5.10 Test: correr la resolución dos veces es idempotente (mismos `caso_id`)
- [ ] 5.11 Implementar `femiscraper/casos/resolucion.py`
- [ ] 5.12 Correr — verdes

## 6. Calibración del umbral de trigramas

- [ ] 6.1 Barrido del umbral contra los merges conocidos (Fierro, Mamaní, Verdi) y los splits que deben conservarse; elegir el valor y **documentarlo** en `docs/resolucion-casos.md` con la tabla del barrido
- [ ] 6.2 Test: con el umbral elegido, los 3 merges conocidos ocurren y ningún par de nombres claramente distintos se une
- [ ] 6.3 **Punto de decisión:** si no existe un umbral que logre las dos cosas, la regla 3 se desactiva por default y los casos tipo *Verri*/*Verdi* pasan al override manual. Documentarlo y seguir

## 7. Conteo y repository

- [ ] 7.1 Test: `femicidios_confirmados()` devuelve **casos**, no noticias
- [ ] 7.2 Test: `contar_casos()` devuelve el par `(identificados, notas_sin_identificar)` y **no** un total sumado
- [ ] 7.3 Test: un caso con 33 notas cuenta **1**
- [ ] 7.4 Test: las notas `contexto` y `no_aplica` no participan de la resolución (`caso_id IS NULL`)
- [ ] 7.5 Implementar en `femiscraper/storage/repository.py`
- [ ] 7.6 Correr — verdes

## 8. CLI

- [ ] 8.1 Test: `resolver-casos --help` lista `--dry-run`, `--reset`, `--limit`
- [ ] 8.2 Test: `--dry-run` no escribe ningún `caso_id` e imprime los grupos propuestos con la regla de cada uno
- [ ] 8.3 Test: `--reset` deja todos los `caso_id` en NULL sin tocar `casos_merge_manual`
- [ ] 8.4 Implementar el subcomando; el resumen separa los merges por regla y destaca los de trigramas como "revisar"
- [ ] 8.5 Correr — verdes

## 9. MCP

- [ ] 9.1 Test: `consultar_caso(caso_id)` devuelve el caso con sus víctimas y la lista de sus noticias
- [ ] 9.2 Test: `consultar_noticia(id)` conserva el comportamiento que hoy tiene `consultar_caso`
- [ ] 9.3 Test: `estadisticas` reporta casos y notas por separado
- [ ] 9.4 Implementar; actualizar `docs/mcp-client-config.md` y la lista de tools del README
- [ ] 9.5 Suite completa verde

## 10. Datos y validación en producción

- [ ] 10.1 Backup de la DB (`scripts/backup_db.sh`) antes de tocar nada
- [ ] 10.2 Aplicar `0009` y verificar `alembic current`
- [ ] 10.3 Re-extraer las 13 notas multivíctima con `extraer --force` y verificar que el array `victimas` tenga ahora más de 1 elemento donde corresponde
- [ ] 10.4 `resolver-casos --dry-run` y **revisar a mano los grupos propuestos**, con foco en los de la regla 3
- [ ] 10.5 `resolver-casos` y registrar el conteo final: casos `femicidio`, casos `tentativa`, notas sin identificar
- [ ] 10.6 Verificar invariante: `caso_id IS NOT NULL ⟹ tipo_caso IN (femicidio, tentativa)`
- [ ] 10.7 Comparar el conteo por casos contra el registro del proyecto Siempre Vivas, si está disponible — es la validación externa más fuerte que hay

## 11. Documentación

- [ ] 11.1 `docs/resolucion-casos.md`: el problema medido, las tres reglas, el barrido del umbral, el conteo final y las limitaciones
- [ ] 11.2 `ARCHITECTURE.md` y `CLAUDE.md`: la entidad caso y la semántica nueva del conteo
- [ ] 11.3 Vault: F3b y el hub, con el número de casos y la advertencia de que las "sin identificar" van aparte
- [ ] 11.4 Suite completa verde + `ruff check` + `alembic check`
- [ ] 11.5 Archivar el change
