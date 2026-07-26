# Demo transcript: OpenCode + MCP femiscraper

Fecha: 2026-07-26

Cliente: OpenCode

Servidor MCP: `femiscraper` via HTTP Streamable en `http://localhost:8001/mcp/`

## Validacion de tools disponibles

OpenCode detecto y ejecuto correctamente las tools MCP expuestas por `femiscraper`:

- `buscar_noticias`
- `consultar_caso`
- `estadisticas`
- `listar_por_filtros`
- `buscar_texto`

## Query 1: busqueda semantica

Usuario: Busca noticias sobre femicidio en San Pedro 2024.

Tool call:

```json
{
  "tool": "buscar_noticias",
  "arguments": {
    "query": "femicidio en San Pedro 2024",
    "top_k": 3
  }
}
```

Resultado resumido:

- Rank 1: "Este jueves se conocera el veredicto por el femicidio de Tamara Fierro", `todojujuy`, 2026-03-05, https://www.todojujuy.com/jujuy/este-jueves-se-conocera-el-veredicto-el-femicidio-tamara-fierro-n286888
- Rank 2: "Prision perpetua para el acusado del femicidio de Patricia Farfan", `todojujuy`, 2025-06-10, https://www.todojujuy.com/jujuy/prision-perpetua-el-acusado-del-femicidio-patricia-farfan-n274479
- Rank 3: "Tamara Fierro: la fiscalia pidio perpetua para Guerrero y penas de hasta 6 anos para los encubridores", `todojujuy`, 2026-03-02, https://www.todojujuy.com/jujuy/tamara-fierro-la-fiscalia-pidio-perpetua-guerrero-y-penas-6-anos-los-encubridores-n286773

Respuesta del agente:

El MCP devolvio resultados semanticos relevantes. Dos casos citables son Tamara Fierro, con cobertura de TodoJujuy sobre el veredicto en San Pedro, y Patricia Farfan, caso ocurrido en Yavi durante 2024 con sentencia de prision perpetua informada por TodoJujuy.

## Query 2: estadisticas por rango

Usuario: Cuantas noticias hay en marzo de 2026 y como se distribuyen por fuente.

Tool call:

```json
{
  "tool": "estadisticas",
  "arguments": {
    "fecha_desde": "2026-03-01",
    "fecha_hasta": "2026-03-31"
  }
}
```

Resultado:

```json
{
  "fecha_desde": "2026-03-01",
  "fecha_hasta": "2026-03-31",
  "total": 235,
  "por_clasificacion": {
    "sin_clasificar": 235
  },
  "por_fuente": {
    "jujuyaldia": 29,
    "eltribuno": 3,
    "elsubmarino": 6,
    "somosjujuy": 88,
    "pregon": 45,
    "todojujuy": 56,
    "portaldelnorte": 5,
    "jujuynoticias": 3
  },
  "por_departamento": {}
}
```

Respuesta del agente:

En marzo de 2026 hay 235 noticias en el corpus. La mayor cantidad proviene de `somosjujuy` con 88, seguida por `todojujuy` con 56 y `pregon` con 45. Todas figuran como `sin_clasificar` porque el corpus consultado aun no tiene clasificacion NLP aplicada.

## Query 3: busqueda mixta sobre Pregon y tentativas

Usuario: Dame las 3 noticias mas recientes de Pregon sobre tentativas.

Tool call:

```json
{
  "tool": "buscar_noticias",
  "arguments": {
    "query": "tentativas de femicidio Pregon",
    "top_k": 3,
    "fuente": ["pregon"]
  }
}
```

Resultado resumido:

- Rank 1: "Jujeno asesinado en Tarija: aseguran que fue un crimen de odio homofobico", `pregon`, 2026-05-08, https://www.pregon.com.ar/nota/29826/2026/05/jujeno-asesinado-en-tarija--aseguran-que-fue-un-crimen-de-odio-homofobico
- Rank 2: "Comienza el juicio oral por el femicidio de Tamara Fierro", `pregon`, 2026-02-03, https://www.pregon.com.ar/nota/29411/2026/02/comienza-el-juicio-oral-por-el
- Rank 3: "Incendio en Ciudad de Nieva: detuvieron a un hombre por el homicidio", `pregon`, 2026-05-04, https://www.pregon.com.ar/nota/29784/2026/05/incendio-en-ciudad-de-nieva--detuvieron-a-un-hombre-por-el-homicidio

Respuesta del agente:

El servidor MCP aplico el filtro `fuente=["pregon"]` y retorno 3 resultados semanticos. Como las noticias estan `sin_clasificar`, la busqueda por tentativa se resuelve semanticamente contra contenido/titulo y no por etiqueta estructurada.

## Query 4: consulta de caso completo

Usuario: Dame el detalle completo del caso con id 938.

Tool call:

```json
{
  "tool": "consultar_caso",
  "arguments": {
    "id": 938
  }
}
```

Resultado resumido:

- Titulo: "Este jueves se conocera el veredicto por el femicidio de Tamara Fierro"
- Fuente: `todojujuy`
- Fecha: 2026-03-05
- URL: https://www.todojujuy.com/jujuy/este-jueves-se-conocera-el-veredicto-el-femicidio-tamara-fierro-n286888
- Contenido completo: presente
- JSONB de victimas/agresores/lugares: `null` en este registro

## Validaciones negativas

Se verifico que las tools devuelven errores MCP legibles:

- `consultar_caso(id=999999)` -> `noticia con id=999999 no existe`
- `buscar_texto(termino="   ")` -> `termino no puede estar vacio`
- `listar_por_filtros(clasificacion=["inexistente"])` -> `clasificaciones invalidas: {'inexistente'}`
- `buscar_noticias(fecha_desde="2026-05-01", fecha_hasta="2026-04-01")` -> `fecha_desde no puede ser mayor que fecha_hasta`


## Query 5: busqueda semantica sobre Palpala

Usuario: Busca noticias sobre femicidios en Palpala.

Tool call:

```json
{
  "tool": "buscar_noticias",
  "arguments": {
    "query": "femicidios en Palpala",
    "top_k": 5
  }
}
```

Resultado resumido:

- No se encontraron casos etiquetados como femicidio en Palpala en el corpus actual.
- La busqueda semantica retorno articulos policiales de Palpala (robos, amenazas, detenciones) y femicidios de otras localidades (Tamara Fierro, Daniela Mamaní, La Quiaca).

Respuesta del agente:

En las noticias indexadas no hay un caso confirmado como femicidio en Palpala. El corpus policial de Palpala actualmente incluye otros delitos; los femicidios cercanos geograficamente corresponden a otros departamentos.

## Resultado

La prueba end-to-end con OpenCode fue exitosa: el cliente pudo descubrir y ejecutar las 5 tools del servidor MCP `femiscraper`, recibir datos JSON estructurados, citar noticias por `fuente` y `url`, y manejar errores esperados via `ToolError`.
