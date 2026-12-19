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

- [ ] 4.1 Despliegue
- [x] 4.2 `pregon`: no hace falta correrlo en producción (ver 3.5)
- [ ] 4.3 `scrape --fuente jujuyalmomento --ids 210262-211274 --desde 2026-11-22 --hasta 2026-12-16`
- [ ] 4.4 Conteo por medio y fecha para el informe
