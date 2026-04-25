# Spec: Source Validation — Validación de fuentes de scraping

**Capacidad:** `source-validation`
**Fase TF:** F2
**Estado:** base — implementado 2026-04-19 (change `validate-sources`)
**Última actualización:** 2026-04-19

---

## Overview

Script standalone `scripts/validate_sources.py` que verifica la disponibilidad HTTP de las
10 fuentes de scraping, captura snapshots HTML como fixtures reutilizables, aplica heurísticas
de selectores CSS para verificar si los patrones de `crashscraper-patterns.md` siguen vigentes,
y genera un reporte markdown con la matriz de resultados.

Se ejecuta manualmente al inicio de F2 y antes de cualquier cambio de dominio/sección.

---

## Requirements

### Requirement: Script de validación ejecutable standalone

El sistema SHALL proveer un script `scripts/validate_sources.py` ejecutable con `uv run python scripts/validate_sources.py`, que NO importa módulos del package `femiscraper/` y que puede correr antes de que exista cualquier infraestructura de scrapers o base de datos.

#### Scenario: Ejecución en repo recién clonado sin infraestructura

- **WHEN** el repo solo contiene `openspec/`, `pyproject.toml` con dependencias `requests` y `beautifulsoup4`, y el propio script
- **THEN** `uv run python scripts/validate_sources.py` corre hasta terminar sin `ImportError`
- **AND** NO se crea ninguna conexión a base de datos
- **AND** el script no intenta importar `femiscraper.config`, `femiscraper.storage` ni `femiscraper.scrapers`

### Requirement: GET HTTP a las 10 URLs de policiales

El sistema SHALL realizar exactamente un GET HTTP a cada una de las 10 URLs de sección listadas en `openspec/specs/scraping.md` (El Tribuno, Portal del Norte, El Submarino, Somos Jujuy, Jujuy al Momento, Pregón, Jujuy Noticias, Todo Jujuy, Qué Pasa Jujuy, Jujuy al Día), usando un User-Agent de browser (Chrome desktop), timeout de 15 segundos, y un delay mínimo de 1.5 segundos entre requests para respetar los servidores remotos.

#### Scenario: Run exitoso sobre las 10 fuentes

- **WHEN** se ejecuta el script con conectividad de red y las 10 URLs responden HTTP 2xx
- **THEN** el script registra para cada medio: `fuente`, `url`, `http_status`, `response_size_bytes`, `elapsed_ms`
- **AND** el tiempo total del run es al menos `9 * 1.5 = 13.5 segundos` (delay acumulado entre los 10 GETs)
- **AND** el código de salida es `0`

#### Scenario: Un medio responde con error

- **WHEN** alguna de las 10 URLs responde con HTTP 4xx/5xx o timeout
- **THEN** el script registra el fallo con la causa (status code o excepción `requests`)
- **AND** continúa con los medios restantes (no aborta el run)
- **AND** el código de salida final es `1`

#### Scenario: User-Agent usado en todos los requests

- **WHEN** el script hace GET a cualquier URL
- **THEN** el header `User-Agent` contiene `Mozilla/5.0` y el token `Chrome`
- **AND** se usa el mismo User-Agent para las 10 fuentes (incluyendo Jujuy al Día)

### Requirement: Captura de snapshots HTML como fixtures

El sistema SHALL guardar el HTML crudo de cada listado exitoso en `tests/fixtures/html/<fuente>/listado.html`, donde `<fuente>` es el ID canónico del medio definido en `openspec/specs/scraping.md` (ej. `eltribuno`, `somosjujuy`, `jujuyaldia`). El archivo SHALL contener el cuerpo de la respuesta HTTP sin transformación.

#### Scenario: Snapshot generado para cada medio que responde 2xx

- **WHEN** el GET a un medio retorna HTTP 2xx
- **THEN** existe el archivo `tests/fixtures/html/<fuente>/listado.html`
- **AND** el archivo es idéntico byte-a-byte al `response.content` recibido
- **AND** el directorio padre `tests/fixtures/html/<fuente>/` se crea si no existe

#### Scenario: No se genera snapshot para medio con error

- **WHEN** el GET a un medio falla con 4xx/5xx o excepción
- **THEN** NO se crea el archivo `tests/fixtures/html/<fuente>/listado.html`
- **AND** si el archivo ya existía de un run previo, NO se sobreescribe

### Requirement: Heurística de verificación de patrón

El sistema SHALL aplicar, para cada uno de los 6 medios con referencia en `openspec/references/crashscraper-patterns.md` (El Tribuno, Somos Jujuy, Jujuy al Momento, El Submarino, Pregón, Todo Jujuy), el selector CSS de listado documentado para ese medio, y registrar cuántos elementos matchea. Para los 4 medios sin referencia previa (Portal del Norte, Jujuy Noticias, Qué Pasa Jujuy, Jujuy al Día), el sistema SHALL marcar el resultado como `N/A - reimplementar`.

#### Scenario: Selector del patrón matchea en el HTML actual

- **WHEN** el snapshot de un medio con referencia se parsea con el selector documentado en `crashscraper-patterns.md`
- **AND** el selector matchea al menos 1 elemento
- **THEN** el campo `patron_aplica` del reporte es `"probable"` para ese medio

#### Scenario: Selector del patrón no matchea

- **WHEN** el snapshot se parsea con el selector documentado
- **AND** el selector matchea 0 elementos
- **THEN** el campo `patron_aplica` es `"no"` para ese medio
- **AND** el reporte marca el medio para revisión manual del HTML

#### Scenario: Medio sin referencia previa

- **WHEN** el medio es uno de los 4 sin entrada en `crashscraper-patterns.md`
- **THEN** el campo `patron_aplica` es `"n/a - reimplementar"`
- **AND** el snapshot queda capturado para análisis manual en el change `add-<fuente>-scraper` correspondiente

### Requirement: Reporte de validación en `docs/`

El sistema SHALL generar un reporte markdown en `docs/validacion-fuentes-<YYYY-MM-DD>.md` con una matriz que cubre los 10 medios y las columnas: `medio`, `id fuente`, `url probada`, `http`, `size_bytes`, `elapsed_ms`, `patron_aplica`, `selectores_match`, `divergencias`, `recomendacion`. El reporte SHALL incluir también: timestamp del run, User-Agent usado, versión de `requests`/`beautifulsoup4`, y una sección de resumen con el conteo de medios OK / con divergencia / caídos.

#### Scenario: Reporte generado tras un run completo

- **WHEN** el script finaliza tras procesar los 10 medios
- **THEN** existe el archivo `docs/validacion-fuentes-2026-04-19.md`
- **AND** contiene una tabla markdown con 10 filas de datos
- **AND** contiene la sección de resumen con los conteos
- **AND** contiene el User-Agent y las versiones de dependencias usadas

#### Scenario: Recomendación por medio

- **WHEN** un medio tiene `http 2xx` y `patron_aplica = "probable"`
- **THEN** la columna `recomendacion` dice `"usar patrón crashscraper"`

- **WHEN** un medio tiene `http 2xx` y `patron_aplica = "no"`
- **THEN** la columna `recomendacion` dice `"reimplementar - HTML cambió"`

- **WHEN** un medio tiene `http >= 400` o falló con excepción
- **THEN** la columna `recomendacion` dice `"medio caído - investigar antes de implementar"`

### Requirement: Actualización de la tabla de validación en crashscraper-patterns.md

El sistema SHALL rellenar la sección "Registro de validación de URLs" al final de `openspec/references/crashscraper-patterns.md` con los resultados del run, usando los símbolos `✅` (OK), `⚠️` (divergencia) o `❌` (caído) por medio, y la fecha de verificación.

#### Scenario: Tabla al final del archivo queda completada

- **WHEN** el script finaliza tras procesar los 10 medios
- **THEN** la tabla `| Medio | URL femiscraper probada | HTTP | Selectores OK | Divergencias observadas | Fecha verificación |` en `crashscraper-patterns.md` tiene las 10 filas completas
- **AND** cada celda de `HTTP` contiene el código numérico (ej. `200`, `404`)
- **AND** cada celda de `Fecha verificación` contiene `2026-04-19`
- **AND** la columna `Selectores OK` usa `✅` / `⚠️` / `❌` según corresponda

### Requirement: Código de salida exitoso/fallido

El sistema SHALL retornar código de salida `0` cuando las 10 fuentes respondieron HTTP 2xx, y `1` cuando al menos una falló (excepción o status >= 400), para permitir encadenarlo en CI a futuro.

#### Scenario: Todos los medios OK

- **WHEN** los 10 GETs retornan HTTP 2xx
- **THEN** el proceso termina con código `0`

#### Scenario: Al menos un medio falla

- **WHEN** 9 medios retornan 2xx y 1 retorna 404
- **THEN** el proceso termina con código `1`
- **AND** el reporte en `docs/` y los snapshots de los 9 medios exitosos se generaron igual antes de salir
