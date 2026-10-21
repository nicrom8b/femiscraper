## Purpose

Permite poblar el corpus hacia atrás desde una fecha configurable, por fuente y
sin afectar la ingesta diaria, reportando el rango temporal realmente alcanzado.

## ADDED Requirements

### Requirement: Corrida de backfill sobre una ventana histórica

El sistema SHALL permitir ejecutar el scraping con una ventana
`[desde, hasta]` explícita que overridea el piso `FECHA_LIMITE` únicamente para
esa corrida, sin modificar el valor de configuración usado por la ingesta diaria.

#### Scenario: La corrida histórica ignora el piso diario
- **WHEN** se ejecuta `scrape --fuente <id> --desde 2021-01-01`
- **THEN** el scraper pagina hacia atrás hasta encontrar artículos anteriores a
  `2021-01-01` o hasta agotar el archivo del medio, aunque `FECHA_LIMITE` sea
  `2025-01-01`

#### Scenario: La ingesta diaria no se ve afectada
- **WHEN** termina una corrida de backfill
- **THEN** una corrida posterior sin `--desde` vuelve a cortar en `FECHA_LIMITE`
  y no re-pagina el histórico

### Requirement: Idempotencia y reanudación

La corrida de backfill SHALL ser idempotente: re-ejecutarla sobre el mismo rango
NO SHALL duplicar noticias ya persistidas, de modo que una corrida interrumpida
pueda reanudarse repitiendo la invocación.

#### Scenario: Segunda corrida no duplica
- **WHEN** se repite el backfill de una fuente ya procesada
- **THEN** `guardadas` es 0 para los artículos ya presentes y `duplicadas`
  refleja los ya existentes

#### Scenario: Reanudación tras corte
- **WHEN** una corrida se interrumpe y se vuelve a ejecutar con el mismo rango
- **THEN** el sistema retoma sin volver a descargar artículos ya persistidos

### Requirement: Reporte del alcance por fuente

Al finalizar, el sistema SHALL reportar por fuente la cantidad guardada y el
rango temporal efectivamente cubierto `[más viejo, más nuevo]`, de forma de
distinguir "se alcanzó la meta" de "el medio no archiva más atrás".

#### Scenario: Resumen con rango efectivo
- **WHEN** termina una corrida de backfill
- **THEN** el resumen muestra, por fuente, el mínimo y el máximo de `fecha`
  entre las noticias persistidas en esa corrida

### Requirement: Cobertura best-effort con límites explícitos

El sistema SHALL tratar como información (no como error) que una fuente no
alcance la fecha objetivo por restricción del propio medio, y SHALL registrar
cada medio con archivo no navegable como limitación conocida.

#### Scenario: Fuente sin archivo profundo
- **WHEN** una fuente solo expone artículos recientes y no llega a la fecha objetivo
- **THEN** la corrida finaliza sin error y documenta el techo real de esa fuente
