## Context

La capa 2 (`ExtractorLLM`, DeepSeek V4 Flash) hace una llamada por nota y devuelve `tipo_caso` más los campos UFEM, que solo se persisten para `femicidio` y `tentativa`. `departamento` y `municipio` son texto libre: mezclan departamentos jujeños, departamentos de otras provincias y valores como «Capital» o «sin_dato», y faltan en un tercio de las notas de caso y en todas las de contexto. No sirven para decidir la jurisdicción.

## Goals / Non-Goals

**Goals:**
- Saber, para cada nota relevante, si el hecho ocurrió fuera de Jujuy, con un valor explícito para «no se sabe».
- Completar el dato en el corpus existente sin alterar las clasificaciones ni las cifras ya informadas.
- Que el chat y la landing puedan filtrar o marcar esas notas.

**Non-Goals:**
- Normalizar `departamento` / `municipio` ni agregar un campo `provincia`.
- Excluir del corpus o del índice las notas de otras provincias.
- Cambiar el system prompt del chatbot.

## Decisions

**Booleano de tres estados en lugar de un campo `provincia`.** La pregunta que hay que responder es binaria (¿cuenta para Jujuy?) y un booleano es más fácil de completar bien que el nombre normalizado de una provincia. `NULL` significa «sin determinar» y cubre dos situaciones que no hace falta distinguir: la nota todavía no fue evaluada, o el texto no permite ubicar el hecho.

**`NULL` no es «fuera».** Los medios son jujeños, así que una nota que no nombra la provincia es más probablemente local que externa. El filtro que excluye otras provincias (`fuera_de_jujuy=false`) devuelve las notas en `false` y en `NULL`; solo `fuera_de_jujuy=true` devuelve exclusivamente las marcadas. Excluir por duda haría perder casos locales, que es el error más caro para el observatorio.

**Cuenta el lugar del hecho.** Es el criterio ya validado para la evaluación (Anexo B del informe: «cuenta el lugar del hecho y no el del juicio»). Una víctima jujeña asesinada en Salta es `true`; una marcha en Jujuy por un caso de otra provincia es `false`, porque el hecho que cubre la nota es la marcha.

**El campo vale para los tres tipos, no solo para los casos.** A diferencia de los campos UFEM, que el modelo inventa sobre notas de contexto, la jurisdicción es una propiedad de cualquier nota. Se persiste para `femicidio`, `tentativa` y `contexto`, y queda en `NULL` para `no_aplica` y para las abstenciones.

**Reproceso con una llamada propia, no con `extraer --force --todas`.** Volver a correr la extracción completa reclasificaría las 2.500 notas: el modelo no es determinista, pisaría las 73 etiquetas manuales y movería las cifras del informe. El comando `jurisdiccion` usa un prompt corto (`data/prompt_jurisdiccion.md`) que devuelve solo `{"fuera_de_jujuy": ...}` y escribe solo esa columna. La definición del campo es la misma en los dos prompts.

**Llamadas en paralelo, escrituras en un solo hilo.** El costo del reproceso es espera de red, no CPU. Se usan pocos hilos (4 por defecto) para las llamadas y la sesión de SQLAlchemy se toca solo desde el hilo principal, con un commit cada 25 notas para que una interrupción no pierda lo hecho.

**El reproceso es reanudable por construcción.** Toma las relevantes con `tipo_caso` de los tres tipos y `fuera_de_jujuy IS NULL`. Al reanudar vuelve a preguntar por las que el modelo dejó en `null`; es un costo menor y evita una columna más para registrar «ya evaluada».

## Risks / Trade-offs

- **El modelo puede equivocar la jurisdicción** (localidades homónimas, notas que nombran dos lugares) → se mide sobre una muestra después del reproceso, comparando con `departamento` donde es un departamento jujeño canónico.
- **Las notas de contexto sin hecho localizado** (estadísticas nacionales, leyes) quedan en `null` o en `true` según el texto → aceptable: el filtro por defecto no las pierde.
- **El chatbot puede no usar el filtro** → las descripciones de las tools indican cuándo usarlo y cada nota trae el campo, así que el modelo ve la marca aunque no filtre.
- **Cambio de criterio sin validar** → la decisión de conservar con marca es del autor (15/11); queda registrada como pendiente de confirmación con la co-directora. El cambio es reversible: la columna no altera la clasificación.

## Migration Plan

1. Migración `0010` (columna nullable, sin reescritura de la tabla).
2. Desplegar el código: imágenes nuevas, MCP recreado con `--no-deps`, `chatbot-api-1` reiniciado.
3. Backup y reproceso con `jurisdiccion` en el servidor (carga de red, no de CPU).
4. Verificación y prueba de humo.

Vuelta atrás: el código anterior ignora la columna; `alembic downgrade 0009` la elimina.
