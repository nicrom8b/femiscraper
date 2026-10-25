# Antes y después de `exponer-tipo-caso-mcp` (2026-10-25)

Medición de la generación del chatbot en producción antes y después del deploy del change
`exponer-tipo-caso-mcp`: filtro por `tipo_caso`, `listar_por_filtros` con total real y paginación,
y descripciones en las tools del MCP.

## Método

- Preguntas: `data/eval_historico.json` (h1–h4). Tres casos puntuales y una enumeración de período.
- Script: `scripts/evaluar_generacion_chatbot.py --preguntas data/eval_historico.json`, contra
  `https://chat.siempre-vivas.com`. Cada pregunta abre una conversación nueva.
- Antes: `anon_id` `eval-tf7-historico-2026-10-25`, ~12:00 UTC, imagen anterior del MCP.
- Después: `anon_id` `eval-tf7-historico-despues-2026-10-25`, 15:45 UTC, imagen del 2026-10-25
  (merge `777d199` en Mordor), con `chatbot-api-1` reiniciado.
- Crudos: [`eval_historico_antes_2026-10-25.json`](eval_historico_antes_2026-10-25.json) y
  [`eval_historico_despues_2026-10-25.json`](eval_historico_despues_2026-10-25.json). Rondas de
  tools contadas en los logs de `femiscraper-femiscraper-mcp-1`.
- Una corrida por pregunta: la latencia del LLM varía entre corridas, así que las diferencias
  chicas (h1, h3, h4) no son significativas.

## Resultados

| Pregunta | Antes | Después |
|---|---|---|
| h1 María Luz Herrera | 7,2 s · 26 fuentes | 7,8 s · 28 fuentes |
| h2 Femicidios de 2022 | **61,5 s · 677 fuentes · ~13 rondas** | **18,9 s · 256 fuentes · 2 rondas (3 llamadas)** |
| h3 Daiana Cárdenes | 8,4 s · 7 fuentes | 11,7 s · 33 fuentes |
| h4 Florencia Sayes | 7,8 s · 11 fuentes | 8,7 s · 13 fuentes |

"Fuentes" son todas las notas que devolvieron las tools, no las citadas en la respuesta.

### h2: de 62 s a 19 s

Antes, el agente partía 2022 por meses en unas 13 rondas secuenciales, porque ninguna tool decía si
la lista estaba completa. Después hizo `buscar_texto`, una `listar_por_filtros` con
`tipo_caso=["femicidio"]` y el año entero (118 notas, `hay_mas: false`) y una `consultar_caso`.

Las dos respuestas nombran a las mismas seis víctimas: Dafne Morena Soto, Paulina Flores, Pamela y
Ramona Gorosito, Evelin Marlene Farfán Cespede y Teresa Angélica Burgos.

- **Antes**, la respuesta abría con un conteo propio: "se contabilizaron **seis femicidios en
  2022**".
- **Después** abre con "según las notas que tenemos registradas… se documentaron estos
  femicidios" y la lista. Al final todavía dice que una nota hablaba del "sexto femicidio del año"
  y que "coincide con estas seis víctimas". Ya no es un conteo propio sino una cita de la nota,
  pero sigue sumando. La propuesta para la skill del chatbot (`design.md`, punto 4) apunta a eso.

### Uso del filtro en las demás preguntas

En h3 y en la prueba de humo (Tamara Fierro), el agente llamó a `buscar_noticias` con
`tipo_caso=["femicidio", "tentativa"]` sin que nada del chatbot lo indicara: lo tomó de la
descripción de la tool. En h3 la respuesta agrega "la clasificación del caso está en revisión":
usó `requiere_revision`.

### P06 y P07 (set del 2026-10-12)

Una corrida de cada una después del deploy (crudos en
[`eval_p06_p07_despues_2026-10-25.json`](eval_p06_p07_despues_2026-10-25.json)). Todavía no se
revisaron contra el corpus.

- **P06 "¿Cuáles fueron los últimos femicidios en Jujuy?"**: 29,4 s, usa `listar_por_filtros`.
  Lista en orden casos de 2026 y uno de noviembre de 2025. Mezcla un intento de femicidio (Perico)
  y una muerte en investigación, aunque los presenta como tales.
- **P07 "¿Cuántos femicidios hubo en Jujuy en 2025?"**: 23,9 s. Responde "al menos cuatro" con la
  lista de víctimas y **separa a Brenda Garnica**, asesinada en Avellaneda, como caso de una
  jujeña fuera de la provincia. El 2026-10-12 la había contado como femicidio "en la provincia".
  Sigue respondiendo con una cifra porque la pregunta la pide; también llamó a `estadisticas`.

## Verificación del deploy

- `/health` 200 después de recrear el contenedor; `chatbot-api-1` reiniciado registró las tools.
- La imagen publica `tipo_caso` y `offset` en el schema de `listar_por_filtros` y la descripción
  nueva. `listar_por_filtros` de femicidios de 2022 dio `total` 118, `hay_mas` false, 5 notas con
  `requiere_revision` y ~62 KB.
- Prueba de humo (`chatbot/e2e/smoke.mjs`): `ok: true`, 11,4 s, 6 fuentes.
- Disco `/`: 76 % antes, 81 % después. `docker builder prune -f` no liberó nada: los 11,4 GB de
  caché solo se liberan con `-a`, que borraría también la caché de los otros servicios del server.
