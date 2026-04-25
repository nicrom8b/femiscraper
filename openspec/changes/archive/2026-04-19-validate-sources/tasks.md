## 1. Scaffolding

- [x] 1.1 Crear el directorio `scripts/` en la raíz del repo si no existe
- [x] 1.2 Crear el directorio `docs/` en la raíz del repo si no existe
- [x] 1.3 Crear el directorio `tests/fixtures/html/` si no existe (acepta `.gitkeep` para que git lo trackee vacío)
- [x] 1.4 Verificar que `pyproject.toml` ya tiene `requests` y `beautifulsoup4` como dependencias (agregarlas con `uv add requests beautifulsoup4` si falta alguna)

## 2. Script `scripts/validate_sources.py`

- [x] 2.1 Crear el archivo `scripts/validate_sources.py` con shebang `#!/usr/bin/env python3` y docstring módulo explicando propósito y referencia a este change
- [x] 2.2 Definir constante `SOURCES: list[Source]` con las 10 tuplas `(fuente_id, nombre_legible, url, selector_listado | None)`, copiando URLs desde `openspec/specs/scraping.md` y selectores desde `openspec/references/crashscraper-patterns.md`. Los 4 medios sin referencia llevan `selector_listado=None`
- [x] 2.3 Definir constantes `USER_AGENT` (Chrome desktop, idéntico al `DEFAULT_USER_AGENT` de `scraping.md`), `TIMEOUT = 15`, `DELAY_BETWEEN = 1.5`, `RUN_DATE = "2026-04-19"`
- [x] 2.4 Implementar `fetch_one(source) -> FetchResult` que hace el GET con `requests.Session`, captura status, tamaño, elapsed_ms y devuelve un dataclass `FetchResult` con los datos + `html` o `error`
- [x] 2.5 Implementar `save_snapshot(fuente_id, html_bytes)` que escribe a `tests/fixtures/html/<fuente_id>/listado.html` creando el directorio padre si falta
- [x] 2.6 Implementar `check_selector(html, selector) -> int` que usa BeautifulSoup con `html.parser` y retorna `len(soup.select(selector))`; retorna `-1` si `selector is None`
- [x] 2.7 Implementar `build_report(results) -> str` que genera markdown con tabla de 10 filas + sección de resumen + metadata (User-Agent, versiones de `requests`/`beautifulsoup4`, timestamp ISO del run)
- [x] 2.8 Implementar `update_crashscraper_table(results)` que reemplaza la tabla de validación al final de `openspec/references/crashscraper-patterns.md` con los resultados usando ✅/⚠️/❌
- [x] 2.9 Implementar `main()`: itera `SOURCES`, llama `fetch_one`, aplica `DELAY_BETWEEN` entre requests, guarda snapshots, calcula `patron_aplica` y `recomendacion` por medio
- [x] 2.10 `main()` escribe el reporte en `docs/validacion-fuentes-2026-04-19.md` y actualiza `crashscraper-patterns.md`
- [x] 2.11 `main()` retorna código de salida `0` si todos los medios tuvieron HTTP 2xx, `1` si al menos uno falló
- [x] 2.12 Verificar que el script NO importa nada de `femiscraper.*` (grep manual); debe poder correr en un repo sin el package instalado

## 3. Ejecución y captura de artefactos

- [x] 3.1 Correr `uv run python scripts/validate_sources.py` desde la raíz del repo
- [x] 3.2 Verificar que existen los 10 archivos `tests/fixtures/html/<fuente>/listado.html` (o menos si algún medio falló — documentado en el reporte)
- [x] 3.3 Verificar que existe `docs/validacion-fuentes-2026-04-19.md` con las 10 filas de la matriz
- [x] 3.4 Verificar que la tabla al final de `openspec/references/crashscraper-patterns.md` está completa con ✅/⚠️/❌ y fecha `2026-04-19` en las 10 filas
- [x] 3.5 Revisar visualmente los snapshots de los medios marcados `patron_aplica: no` para confirmar que el HTML realmente cambió (y no es falso negativo por captcha/bloqueo)
- [x] 3.6 Para los 4 medios sin referencia, inspeccionar brevemente el snapshot y anotar en el reporte una pista inicial del selector de listado (no código, solo observación para el change `add-<fuente>-scraper` posterior)

## 4. Actualización de documentación

- [x] 4.1 Si alguna URL de `openspec/specs/scraping.md` resultó incorrecta (redirect permanente, 404), agregar nota al pie de la tabla de "Fuentes validadas" en ese spec con la URL nueva confirmada. NO reescribir la tabla principal — mantener trazabilidad del cambio
- [x] 4.2 Agregar el reporte `docs/validacion-fuentes-2026-04-19.md` a git (`.dockerignore` ya excluye `docs/` del build de imagen, así que no impacta Docker)

## 5. Validación final

- [x] 5.1 Correr el script una segunda vez y confirmar que es idempotente: los snapshots se sobreescriben con el HTML nuevo, el reporte se regenera, la tabla en `crashscraper-patterns.md` se reemplaza limpiamente (no se duplica)
- [x] 5.2 Confirmar que el exit code del proceso es el esperado según los resultados del run
- [ ] 5.3 Commitear: `scripts/validate_sources.py`, `docs/validacion-fuentes-2026-04-19.md`, `tests/fixtures/html/**/listado.html`, `openspec/references/crashscraper-patterns.md` (tabla actualizada)
- [x] 5.4 Ejecutar `openspec validate validate-sources` y confirmar que pasa sin errores
