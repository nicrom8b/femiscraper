## 1. Diagnóstico (2026-12-19)

- [x] 1.1 `jujuyalmomento`: `/-n<ID>` responde 301 a la URL canónica (HEAD alcanza); id inexistente → 301 a la home; sección en `articleSection`
- [x] 1.2 `pregon`: sitemap de ~1,7 MB con 1.261 notas propias (jun–dic 2026), sin fecha ni sección; 45 de noviembre; URLs guardadas con slug distinto al del sitemap

## 2. Tests primero

- [x] 2.1 `BaseScraper._pedido` devuelve la respuesta (HEAD con 301 sin seguir)
- [x] 2.2 `jujuyalmomento --ids`: Policiales, otra sección, ya guardada, inexistente, fuera de ventana
- [x] 2.3 `pregon --sitemap`: agencia, ya guardada por id, otra sección, fuera de ventana, mes fuera de ventana
- [x] 2.4 `existe_prefijo`
- [x] 2.5 CLI: parseo de `--ids` y validaciones

## 3. Implementación

- [x] 3.1 `_pedido` en `base.py`
- [x] 3.2 Modo ids en `jujuyalmomento.py`
- [x] 3.3 Modo sitemap en `pregon.py` y `existe_prefijo` en el repositorio
- [x] 3.4 Flags `--ids` y `--sitemap` en `cmd_scrape`
- [x] 3.5 Suite completa (639) y ruff; prueba real sin guardar contra los sitios (2026-12-19), salteando las URLs de producción:
  - `jujuyalmomento --ids 210262-210291`: 7 notas de Policiales (22 y 23/11), ~5 s por id
  - `pregon --sitemap --desde 2026-11-06 --hasta 2026-12-09`: 145 notas propias en la ventana de meses, **0 por recuperar**. Los ids propios son correlativos: 31385 y 31386 son del 05/11 y 31387 ya es del 10/12. Pregón no publicó notas propias entre el 06/11 y el 09/12: no hay hueco

## 4. Recuperación en producción (con OK)

- [x] 4.1 Despliegue (2026-12-19 09:58 UTC-3, `6115f8a`)
- [x] 4.2 `pregon`: no hace falta correrlo en producción (ver 3.5)
- [x] 4.3 `scrape --fuente jujuyalmomento --ids 210262-211274 --desde 2026-11-22 --hasta 2026-12-16`: 09:59 → 11:27 UTC-3, 1.013 ids, **182 guardadas**, 0 duplicadas, 0 inválidas, sin errores
- [x] 4.4 Conteo por fecha (`jujuyalmomento`; `pregon` 0): 22/11 3 (tarde, posteriores a la última ingesta) · 23/11 8 · 24/11 12 · 25/11 12 · 26/11 10 · 27/11 9 · 28/11 0 · 29/11 4 · 30/11 10 · 01/12 10 · 02/12 11 · 03/12 7 · 04/12 11 · 05/12 0 · 06/12 9 · 07/12 12 · 08/12 6 · 09/12 10 · 10/12 12 · 11/12 2 · 12/12 0 · 13/12 0 · 14/12 12 · 15/12 11 · 16/12 1 (id anterior al de la primera nota del 16/12 que ya estaba). Las 182 quedan `sin_clasificar` para la ingesta programada
