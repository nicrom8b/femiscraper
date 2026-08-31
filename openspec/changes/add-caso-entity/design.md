# Design — add-caso-entity

## Contexto

La corrida de producción de la capa 2 (2026-08-30, 619 noticias) dejó el corpus sub-clasificado, y al medirlo apareció que el conteo de femicidios no es publicable: **184 notas `femicidio` → 49 nombres distintos + 15 "sin identificar"**, y esos 49 todavía colapsan entre sí. En `tentativa` es peor: 49 notas con solo 4 nombres identificados, porque a las sobrevivientes los medios no las nombran.

Tres causas independientes, que este change ataca con mecanismos distintos:

1. **El schema es singular.** `ResultadoExtraccion.victima: str | None` fuerza al modelo a concatenar cuando hay varias víctimas. Verificado: `jsonb_array_length(victimas) = 1` en 185 de 185 notas.
2. **Los nombres varían.** Formas largas y cortas del mismo nombre, acentos inconsistentes, errores de tipeo de la fuente.
3. **Hay víctimas sin nombre.** No hay nada que resolver; hay que reportarlas aparte.

## Goals / Non-Goals

**Goals**

- Que `femicidios_confirmados()` devuelva **casos**, y que el conteo separe lo identificado de lo no identificable.
- Que la identidad del caso sea **persistente y corregible**: si el algoritmo se equivoca, hay dónde arreglarlo sin tocar código.
- Que `consultar_caso` del MCP haga lo que su nombre dice.

**Non-Goals**

- Consolidar atributos a nivel caso (fecha del hecho, `estado_judicial` canónico).
- Agrupar las "sin identificar" por fecha y lugar.
- Una interfaz gráfica de revisión.

## Decisions

### D1 — `caso_id` en `noticias`, no tabla `casos`

Se agrega una columna `caso_id` (entero, nullable) en `noticias` en lugar de una tabla `casos` con atributos propios.

**Por qué.** Una tabla `casos` obliga a decidir, para cada atributo, qué nota del caso gana: ¿el `estado_judicial` de la nota más reciente, o el más avanzado procesalmente? Esa pregunta es de criterio, no técnica, y no está resuelta con la dirección. Con `caso_id` el agrupamiento queda disponible ya, y consolidar atributos después es aditivo: la tabla `casos` puede nacer más adelante tomando `caso_id` como clave.

**Trade-off.** Un caso no tiene identidad fuera del conjunto de noticias que lo apuntan. Si todas sus notas se borraran, el caso desaparece. Aceptable: las noticias no se borran.

### D2 — Matching en cascada, del más seguro al más laxo

La resolución aplica tres reglas en orden y se detiene en la primera que acierta:

| # | Regla | Resuelve | Riesgo de falso merge |
|---|---|---|---|
| 1 | Igualdad tras normalizar (minúsculas, sin acentos, espacios colapsados) | *Daniela Mamaní* = *Daniela Aracelí Mamani* si coinciden los tokens | Nulo |
| 2 | Subconjunto de tokens (todos los tokens de A están en B) | *Tamara Fierro* ⊂ *Tamara Soledad Fierro* | Bajo, pero real: *María González* ⊂ *María González Pérez* pueden ser dos personas |
| 3 | Trigramas (`pg_trgm`) sobre el apellido, con umbral | *Morena Verri* ≈ *Morena Verdi* | Medio |

**Por qué en cascada y no un score único.** Con ~50 nombres el problema es chico y la trazabilidad vale más que la elegancia: cada merge queda etiquetado con la regla que lo produjo, así que una revisión puede pedir "mostrame solo los merges por trigramas", que son los dudosos.

**El umbral de la regla 3 se calibra contra los merges conocidos** (Fierro, Mamaní, Verdi) y se documenta, igual que el 0.45 de la capa 1. No se elige a ojo.

### D3 — Un caso se identifica por el **conjunto** de sus víctimas, no por una

El triple femicidio de Florencio Varela tiene tres víctimas. Si el caso se identificara por "la víctima", habría tres casos donde hay uno.

Así que la clave del caso es el **conjunto normalizado de nombres de víctima**, y dos notas son el mismo caso si sus conjuntos son iguales o si uno contiene al otro (una nota puede mencionar solo a una de las tres). Esto también resuelve las cinco permutaciones del orden: un conjunto no tiene orden.

### D4 — El override manual gana siempre

Tabla `casos_merge_manual` con las decisiones humanas (unir A y B, o separar A de B), con motivo y fecha. La resolución automática la lee y la respeta.

Es el mismo principio que ya rige entre las 73 doradas y el LLM, y que evitó que la corrida de producción pisara el trabajo manual. Sin esto, cada `resolver-casos` volvería a romper las correcciones.

### D5 — El conteo nunca devuelve un solo número

`contar_casos()` devuelve el par **(casos identificados, notas sin identificar)**. Sumarlos sería mentir en las dos direcciones: las 15 notas "sin identificar" pueden ser 15 casos o 1, y no hay forma de saberlo desde el texto.

Esto obliga a que cualquier reporte diga "N casos identificados, más M notas sin víctima identificada", que es lo honesto y además es la práctica de los observatorios.

### D6 — Re-extraer solo las 13 multivíctima

El cambio de schema a plural cambia la forma de la salida del LLM, pero solo 13 notas están mal persistidas. Re-extraer las 233 completas costaría 233 llamadas y volvería a tirar los dados sobre casos que ya están bien.

Se re-extraen las 13 con `extraer --force` restringido por id, y se verifica que el resto quede igual.

## Riesgos / Trade-offs

| Riesgo | Mitigación |
|---|---|
| **Falso merge**: dos mujeres distintas con nombre parecido quedan como un caso | Cada merge registra la regla que lo produjo; los de trigramas se revisan a mano. `--dry-run` muestra los grupos antes de escribir |
| **Falso split**: el mismo caso queda como dos | Es el error menos grave (infla el conteo, no lo oculta) y el override manual lo corrige |
| Las "sin identificar" quedan afuera del conteo principal | Es deliberado (D5) y se reporta explícitamente |
| El umbral de trigramas se elige para que funcione con los 3 merges conocidos y no generaliza | Se documenta como limitación; con ~50 nombres no hay muestra para calibrar mejor |

## Migration Plan

1. `0009`: extensiones `unaccent` y `pg_trgm`, columna `caso_id`, tabla `casos_merge_manual`. Todo aditivo y reversible.
2. Schema a plural + prompt, con la suite verde antes de tocar datos.
3. Re-extraer las 13 multivíctima.
4. `resolver-casos --dry-run` y revisar los grupos propuestos, en particular los de trigramas.
5. `resolver-casos` y registrar el conteo en `docs/resolucion-casos.md`.

**Reverso**: `UPDATE noticias SET caso_id = NULL` deshace la resolución sin tocar nada más.

## Open Questions

- **¿Las notas de `tentativa` entran al mismo espacio de casos que las de `femicidio`?** Una mujer puede aparecer primero como tentativa y después como femicidio (el caso escaló). Si comparten espacio, el caso cambia de `tipo_caso` con el tiempo y hay que decidir cuál gana. Recomendación: espacios separados en este change, y plantear la pregunta a la dirección.
- **¿Un caso fuera de Jujuy cuenta como caso del observatorio?** El corpus tiene cobertura de casos nacionales (Florencio Varela, Loan, Tucumán). Hoy `tipo_caso` no distingue jurisdicción. Es una pregunta de alcance que conviene resolver antes de publicar el número, y probablemente pide una columna aparte.
- **¿Con qué frecuencia corre `resolver-casos`?** Como stage del `ingest` (igual que `extraer`) o a demanda. Recomendación: a demanda hasta que los merges manuales se estabilicen.
