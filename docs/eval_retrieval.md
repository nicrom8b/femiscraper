# Evaluación del retrieval — embedders, BM25 y búsqueda híbrida

Entregable de F5 (y base de `docs/eval_embedders.md`, que cierra F4). Fecha: 2026-10-12.

**Reproducir:**

```bash
# en la imagen serve (necesita el extra `ml` y acceso de lectura a la base)
python scripts/evaluar_retrieval.py --json salida.json --md salida.md
```

Resultados crudos (rankings, métricas por query, comparaciones): `docs/eval_retrieval_resultados_2026-10-12.json`.

> **Actualización 2026-11-14:** las secciones 1 a 9 evalúan el índice original (nota truncada a
> 512 tokens, sin título). Desde el 2026-11-14 producción indexa la nota completa en fragmentos con
> el título: MRR 0,669 y nDCG@5 0,549 con el mismo modelo. Ver la sección 10.

---

## 1. Resumen

| Sistema | MRR | P@5 | R@5 | nDCG@5 |
|---|---:|---:|---:|---:|
| **multilingual-e5-base** (producción) | **0,558** | 0,296 | **0,422** | **0,474** |
| BM25 (línea de base léxica) | 0,551 | 0,278 | 0,366 | 0,417 |
| Híbrido e5 + BM25 (RRF) | **0,603** | **0,304** | 0,410 | 0,465 |
| paraphrase-multilingual-mpnet | 0,411 | 0,209 | 0,201 | 0,275 |
| spanish-similarity (BETO) | 0,362 | 0,148 | 0,251 | 0,268 |

1. **e5 es el mejor de los tres modelos de embeddings**, con diferencia significativa contra BETO (MRR y nDCG@5) y contra mpnet (nDCG@5). Se mantiene en producción.
2. **e5 no supera a BM25**: empatan (MRR +0,007, p = 0,95). En este corpus, la búsqueda léxica rinde lo mismo que la semántica.
3. **La búsqueda híbrida no mejora de forma significativa** a ninguno de los dos (MRR +0,045 sobre e5, p = 0,54; nDCG@5 −0,009). Queda registrada como trabajo futuro (ADR 0003).
4. Con 23 queries, solo las diferencias grandes resultan significativas. Ver §6.

---

## 2. Diseño de la evaluación

La evaluación sigue el **paradigma Cranfield** (Cleverdon, 1967; Voorhees, 2002): una colección
fija de documentos, un conjunto fijo de consultas y juicios de relevancia hechos de antemano. Cada
sistema produce un ranking por consulta y se compara contra esos juicios.

### 2.1 Colección

- **Corpus congelado:** las noticias `relevante` con `fecha_scraping < 2026-07-11` (**206 noticias**).
  Es la colección sobre la que se anotaron los juicios. Evaluar contra el índice actual (717) haría
  contar como errores las relevantes posteriores sin anotar.
- **Texto que se indexa:** el `contenido` de la noticia, igual que el pipeline de producción
  (`embeddings/pipeline.py`).
- Las noticias tienen en promedio **549 palabras** (3.608 caracteres). Esto importa porque los
  modelos truncan la entrada (ver `docs/eval_embedders.md`).

### 2.2 Consultas

**26 consultas** en 8 tipos (`data/rag_eval_set.yaml`), escritas como las haría alguien del
observatorio. **23 se evalúan**; 3 quedan vacías a propósito y no entran en las medias:

- **q09** (violencia por familiar consanguíneo): no hay casos en el corpus. La co-directora decidió
  mantenerla.
- **q14** (mujer indígena) y **q15** (mujer migrante): ninguna noticia del corpus las responde.
  Es un hallazgo: los medios reproducen el subregistro de esos femicidios (ver §8).

### 2.3 Juicios de relevancia

Los `relevant_ids` se construyeron en tres pasos:

1. **Anotación inicial** (2026-07-10), con candidatos de BM25 y búsquedas dirigidas por lugar,
   vínculo, modalidad y fecha.
2. **Validación de la co-directora**, Dra. Carina Gómez (sesión B1, 2026-10-12). Criterio general:
   **cuenta el lugar del hecho, y los hechos fuera de Jujuy se excluyen.** De ahí salieron, entre
   otras, la reformulación de q03 ("femicidio en San Pedro de Jujuy" → "en Fraile Pintado", porque el
   juicio fue en San Pedro pero el hecho, en Fraile Pintado, departamento Ledesma) y la inclusión
   del ataque transodiante de Calilegua como intento de transfemicidio.
3. **Pooling** (estilo TREC; Voorhees y Harman, 2005): se juntaron los 5 primeros resultados de los
   cuatro sistemas y se revisaron los no anotados (322). Se agregaron **36** con fundamento verificable
   en el texto o en un criterio ya validado (p. ej., Daniela Mamaní fue asesinada con arma blanca:
   q11), y se descartaron los de otra provincia, otro caso u otro tema. Quedaron **139** juicios
   positivos.

> [!note] Por qué el pooling cambió los números
> Las métricas solo cuentan como acierto lo anotado. Un documento relevante sin anotar es un
> "falso error" que penaliza al sistema que lo encuentra (Buckley y Voorhees, 2004). Medido sobre
> los mismos rankings, el pooling llevó a BM25 de MRR 0,360 a 0,550 (nDCG@5 de 0,264 a 0,417), y a e5
> de 0,522 a 0,557 (0,439 a 0,474). La anotación incompleta castigaba más a BM25, y la conclusión
> cambió de "e5 gana con claridad" a "e5 y BM25 empatan".

---

## 3. Sistemas comparados

| Sistema | Tipo | Cómo rankea |
|---|---|---|
| `intfloat/multilingual-e5-base` | Embeddings densos | Similitud coseno entre el vector de la consulta y el de cada noticia. Prefijos `query:` / `passage:` |
| `paraphrase-multilingual-mpnet-base-v2` | Embeddings densos | Ídem |
| `hiiamsid/sentence_similarity_spanish_es` | Embeddings densos (BETO) | Ídem |
| **BM25** | Léxico | Okapi BM25 (Robertson y Zaragoza, 2009) sobre el texto en minúsculas separado por espacios (`rank_bm25`). Sin raíces ni stopwords |
| **Híbrido e5 + BM25** | Fusión | Reciprocal Rank Fusion (Cormack, Clarke y Büttcher, 2009) sobre las primeras 50 posiciones de e5 y de BM25 |

**BM25** puntúa cada documento según cuántas veces aparecen los términos de la consulta (con
saturación: la décima aparición suma menos que la primera), cuán raros son esos términos en la
colección (IDF) y la longitud del documento.

**RRF** suma, para cada documento, `1 / (k + posición)` en cada ranking, con `k = 60`. Un documento
bien ubicado en ambas listas supera a uno que solo encabeza una. No necesita calibrar los puntajes de
cada sistema, solo sus posiciones.

---

## 4. Métricas: qué mide cada una

Todas van de **0 a 1** (1 = perfecto) y se promedian sobre las 23 consultas. Se usa **k = 5**: el
chatbot pide por defecto 5 noticias a `buscar_noticias`, así que es lo que la persona efectivamente ve.

| Métrica | Pregunta que responde | Cómo se calcula | Cómo leer el valor |
|---|---|---|---|
| **MRR** (Mean Reciprocal Rank; Voorhees, 1999) | ¿Qué tan arriba aparece la **primera** noticia relevante? | `1 / posición` del primer relevante: 1 si está primero, 0,5 si segundo, 0,2 si quinto, 0 si no aparece | 0,558 ≈ en promedio, el primer relevante está entre la 1.ª y la 2.ª posición. Es la métrica más cercana a "la primera fuente que cita el chatbot es buena" |
| **P@5** (precisión en 5; Manning, Raghavan y Schütze, 2008) | De las 5 noticias devueltas, ¿qué proporción es relevante? | relevantes en el top-5 / 5 | 0,296 ≈ 1,5 de cada 5. **Tiene techo bajo:** si una consulta tiene 1 sola relevante, su máximo es 0,2 |
| **R@5** (recall en 5) | De todas las relevantes, ¿qué proporción aparece en el top-5? | relevantes en el top-5 / total de relevantes | 0,422 ≈ el top-5 trae 4 de cada 10 relevantes. **Tiene techo bajo cuando hay muchas:** q03 tiene 18, y en 5 posiciones entran como máximo 5 |
| **nDCG@5** (Järvelin y Kekäläinen, 2002) | ¿El orden de los 5 resultados es bueno? | Suma de aciertos descontada por posición (`1 / log₂(posición + 1)`), normalizada por el mejor orden posible | 1 = las relevantes ocupan las primeras posiciones. Combina cantidad y orden; es la métrica más completa |

Relevancia **binaria** (relevante o no): no se graduó (muy / algo relevante) porque la anotación no
lo distinguió.

---

## 5. Resultados por tipo de consulta (MRR)

| Tipo | Consultas | e5 | mpnet | BETO | BM25 | Híbrido |
|---|---|---:|---:|---:|---:|---:|
| contexto | q21–q26 | **0,917** | 0,545 | 0,725 | 0,767 | 0,867 |
| geográfica | q01–q04 | **0,875** | 0,153 | 0,288 | 0,758 | 0,792 |
| vínculo | q08, q10 | 0,500 | 0,333 | 0,185 | 0,667 | **0,750** |
| temporal | q05–q07 | 0,283 | 0,219 | 0,142 | 0,567 | **0,583** |
| estado judicial | q17–q19 | 0,444 | **0,667** | 0,100 | 0,093 | 0,417 |
| modalidad | q11–q13 | 0,109 | 0,348 | 0,401 | **0,444** | 0,186 |
| interseccional | q16 | 0,071 | **0,200** | 0,026 | 0,062 | **0,200** |
| abierta | q20 | 0,250 | **1,000** | 0,500 | 0,333 | 0,250 |

Algunos tipos tienen 1 o 2 consultas: una sola consulta mueve todo el promedio. Leer como tendencia.

**Lectura:**

- **e5 es muy bueno en lo temático y lo geográfico** (contexto 0,917, geográfica 0,875): entiende de
  qué trata una noticia y en qué lugar.
- **BM25 es mejor en lo temporal y en la modalidad.** Las consultas temporales nombran meses y años
  ("noviembre 2025"), y la modalidad, palabras concretas ("arma blanca", "asfixia") que aparecen
  textuales en la noticia. Los embeddings no comparan fechas ni privilegian una palabra exacta.
- **Los dos se complementan**, y por eso el híbrido gana en vínculo y temporal. Pero pierde donde e5
  era muy fuerte (geográfica, contexto) y en el total no mejora de forma significativa.

### Fallas que se repiten

- **q19 (sobreseimiento o absolución): ningún sistema encuentra la única noticia relevante** en las
  primeras 50 posiciones. La consulta dice "sobreseído / absolución" y la noticia, "el MPA
  **desestimó** un femicidio". Es un desajuste de vocabulario jurídico que ni BM25 (no comparte
  palabras) ni los embeddings resuelven.
- **q11 y q13 (modalidad), e5 muy bajo** (relevante en las posiciones 18 y 44). El método del
  crimen suele aparecer en una frase dentro de una nota larga; el vector de toda la noticia lo
  diluye. BM25 lo encuentra porque la palabra está.
- **q16 (víctima menor de edad), todos muy bajo.** La edad de la víctima ("15 años") no está en la
  consulta, que dice "menor de edad / adolescente".

---

## 6. ¿Las diferencias son reales? Prueba de significancia

Con 23 consultas, una diferencia de promedios puede deberse a pocas consultas. Para cada par de
sistemas se hizo un **bootstrap pareado** (Efron y Tibshirani, 1993; Sakai, 2006): se remuestrean
las 23 consultas con reposición 10.000 veces y se mide la diferencia de medias en cada remuestreo.

- **Diferencia:** media de (sistema A − sistema B) por consulta.
- **IC 95 %:** rango donde cae el 95 % de las diferencias remuestreadas. **Si incluye el 0, no se
  puede afirmar que uno sea mejor.**
- **p:** probabilidad de observar una diferencia así si en realidad no la hubiera. Convención:
  significativo si p < 0,05.
- **Gana / pierde / empata:** en cuántas consultas A supera, queda debajo o iguala a B.

| Comparación | Métrica | Diferencia | IC 95 % | p | Gana / pierde / empata |
|---|---|---:|---|---:|---|
| e5 vs BM25 | MRR | +0,007 | [−0,162; +0,179] | 0,950 | 8 / 8 / 7 |
| e5 vs BM25 | nDCG@5 | +0,058 | [−0,081; +0,202] | 0,430 | 9 / 9 / 5 |
| e5 vs mpnet | MRR | +0,147 | [−0,056; +0,348] | 0,149 | 13 / 5 / 5 |
| e5 vs mpnet | nDCG@5 | **+0,200** | [+0,016; +0,389] | **0,031** | 11 / 7 / 5 |
| e5 vs BETO | MRR | **+0,196** | [+0,016; +0,373] | **0,032** | 13 / 4 / 6 |
| e5 vs BETO | nDCG@5 | **+0,206** | [+0,059; +0,362] | **0,006** | 14 / 4 / 5 |
| Híbrido vs e5 | MRR | +0,045 | [−0,102; +0,189] | 0,536 | 8 / 3 / 12 |
| Híbrido vs e5 | nDCG@5 | −0,009 | [−0,132; +0,089] | 0,925 | 8 / 6 / 9 |
| Híbrido vs BM25 | MRR | +0,052 | [−0,040; +0,158] | 0,297 | 8 / 5 / 10 |
| Híbrido vs BM25 | nDCG@5 | +0,048 | [−0,045; +0,138] | 0,309 | 11 / 6 / 6 |

En negrita, las significativas (p < 0,05). **Lo único que se puede afirmar es que e5 es mejor que
BETO, y que mpnet en orden (nDCG@5).** El resto es empate estadístico.

---

## 7. Conclusiones

1. **Se mantiene `multilingual-e5-base`** en producción: es el mejor embedder evaluado, con
   diferencias significativas. No hace falta re-embeber (tarea 22 de `add-rag-retrieval`).
2. **El retrieval semántico no supera al léxico en este corpus.** Es un resultado honesto y
   explicable: noticias policiales cortas, con nombres propios, lugares y fechas que BM25 encuentra
   por coincidencia exacta. El valor del componente semántico está en lo temático (contexto,
   políticas, debates), donde e5 es claramente mejor.
3. **La búsqueda híbrida es prometedora pero no demostrada.** Gana en MRR y en los tipos donde cada
   sistema es débil, pero sin significancia y con un costo en nDCG. Decisión diferida: ADR 0003.
4. **El pooling es necesario.** Sin él, la conclusión habría sido "e5 gana con claridad", y era un
   artefacto de la anotación incompleta.

---

## 8. Hallazgo: el subregistro

q14 (mujer indígena) y q15 (mujer migrante) no tienen ninguna noticia relevante en el corpus de
Jujuy. La única candidata migrante (Delicia Mamani) se excluyó porque la desaparición ocurrió en
Córdoba y la víctima no era jujeña. **No significa que esos casos no existan, sino que los medios no
los cubren.** Reproduce el subregistro documentado por Gómez (2023) para migrantes, trabajadoras
sexuales y casos fuera de la capital; para los feminicidios indígenas, la co-directora sugirió
bibliografía específica (*Muertes silenciadas. Notas para pensar los feminicidios indígenas en
Argentina*, revista *Pacha*).

---

## 9. Limitaciones

- **23 consultas:** poder estadístico bajo. Diferencias del orden de 0,05 en MRR no se pueden
  detectar con este tamaño; harían falta bastantes más consultas. Sakai (2016) da un método para
  estimar cuántas según la diferencia que se quiera detectar.
- **Colección chica (206 noticias)** y de un período (ene-2025 a jul-2026). Con el scraping histórico
  (2020 en adelante) la colección crece y los números pueden cambiar. Re-evaluar después.
- **Juicios:** la validación de criterio es de la co-directora; el pooling lo adjudicó el autor, con
  criterios ya validados. Relevancia binaria.
- **Pooling de profundidad 5:** documentos relevantes que ningún sistema puso en su top-5 siguen sin
  anotar. Los números siguen siendo una cota inferior, aunque más ajustada.
- **Modelos comerciales excluidos** (`voyage-3`, `text-embedding-3-small`): el proveedor del proyecto
  (OpenCode Go) no ofrece embeddings, y no se justificaba sumar dos APIs pagas ni enviar el corpus a
  terceros. Ver `docs/eval_embedders.md`.
- **Correcciones posteriores a la evaluación:** el mismo 2026-10-12, aplicando los criterios de la
  sesión B1, salieron del corpus dos noticias que estaban en la colección congelada (1647, Delicia
  Mamani; 1057, caso Loan: hechos fuera de Jujuy). Ninguna era relevante para ninguna consulta. Una
  nueva corrida del script dará 204 noticias en lugar de 206; los resultados de este documento
  corresponden a la colección de 206.
- **Tokenización de BM25 simple** (minúsculas y espacios). Con raíces en español y stopwords podría
  rendir mejor; no se probó.

---

## 10. Indexado de la nota completa (2026-11-14)

Las secciones anteriores comparan modelos con el índice original: se embebía solo `contenido` y e5
truncaba en silencio a 512 tokens. Esta sección evalúa cambiar **qué texto se indexa**, sin cambiar
de modelo (cambio OpenSpec `indexar-notas-fragmentadas`).

**Reproducir** (el modelo en disco y la base por túnel; ver `ARCHITECTURE.md` § 13.3):

```bash
FRAGMENTOS_ACTIVOS=true python scripts/evaluar_retrieval.py --json salida.json \
    --modelos multilingual-e5-base \
    --ruta-modelo multilingual-e5-base=/tmp/multilingual-e5-base --indice-bd
```

Resultados crudos: `docs/eval_retrieval_resultados_2026-11-14.json`. La comparación previa con un
modelo de contexto largo está en `docs/eval_contexto_largo_2026-11-14.json`.

### 10.1 El problema medido

Sobre las 2.490 notas indexadas en producción (2026-11-14):

- El 66,1 % supera los 512 tokens (Todo Jujuy 83 %, Somos Jujuy 80 %, Jujuy al Momento 73 %). En
  esas notas se descartaba una mediana del 38 % del texto.
- El título no entraba al vector.
- Parte del texto es relleno: las 655 notas de Todo Jujuy terminan con el aviso del canal de
  WhatsApp; en Somos Jujuy hay etiquetas «Temas relacionados» y párrafos repetidos (la nota más
  larga tenía 68.676 tokens, casi todo repetición). Quitar el relleno baja el total de tokens a
  indexar de 3,12 millones a alrededor de 1,6 millones.

### 10.2 Sistemas

Todos con `intfloat/multilingual-e5-base`, mismo corpus congelado (202 notas: de las 206 originales,
4 se corrigieron después) y mismas 23 consultas. El primero reproduce exactamente el resultado de la
sección 1.

| Sistema | Qué se indexa | Vectores | MRR | P@5 | R@5 | nDCG@5 |
|---|---|---:|---:|---:|---:|---:|
| e5 truncado (índice anterior) | `contenido`, cortado a 512 tokens | 202 | 0,558 | 0,296 | 0,422 | 0,474 |
| e5 truncado + título | título + `contenido`, cortado a 512 | 202 | 0,629 | 0,313 | 0,444 | 0,519 |
| e5 fragmentado + título | nota completa en fragmentos, cada uno con el título | 686 | 0,646 | 0,339 | 0,471 | 0,537 |
| **e5 fragmentado + título + limpieza** | ídem, sin el relleno | 461 | **0,669** | **0,339** | 0,469 | **0,549** |
| **Índice desplegado** (`buscar_por_similitud` sobre la base) | ídem | 6.034 en total | **0,669** | **0,339** | 0,469 | **0,549** |

Fragmentos: ventanas de 440 tokens que avanzan de a 220; el puntaje de una nota es el de su mejor
fragmento. El índice desplegado se consulta por el mismo camino que usa el MCP, pidiendo el ranking
completo y descartando las notas posteriores al corte: da los mismos rankings que el cálculo fuera
de línea en las 23 consultas.

### 10.3 Significancia (bootstrap pareado, 10.000 remuestreos)

| Comparación | Métrica | Diferencia | IC 95 % | p | Gana / pierde / empata |
|---|---|---:|---|---:|---|
| Desplegado vs índice anterior | MRR | +0,112 | [+0,000, +0,227] | 0,049 | 9 / 3 / 11 |
| Desplegado vs índice anterior | nDCG@5 | +0,075 | [+0,025, +0,130] | 0,003 | 10 / 3 / 10 |
| Desplegado vs truncado + título | MRR | +0,041 | [+0,004, +0,093] | 0,008 | 6 / 1 / 16 |
| Desplegado vs truncado + título | nDCG@5 | +0,030 | [−0,009, +0,071] | 0,124 | 8 / 2 / 13 |
| Con limpieza vs sin limpieza | MRR | +0,024 | [−0,051, +0,102] | 0,557 | 5 / 4 / 14 |
| Truncado + título vs índice anterior | nDCG@5 | +0,045 | [+0,002, +0,091] | 0,039 | 8 / 3 / 12 |

MRR por tipo de consulta, índice anterior → desplegado: temporal 0,283 → 0,511; modalidad 0,109 →
0,366; vínculo 0,500 → 0,750; geográfica 0,875 → 1,000; interseccional 0,071 → 0,167; estado
judicial 0,444 → 0,500; contexto sin cambio (0,917); open-ended 0,250 → 0,100 (dos consultas).
Empeoran q11, q17 y q20.

### 10.4 Cómo se eligió la configuración de fragmentos

La primera implementación (paso de 360 tokens, último fragmento alineado al final) dio MRR 0,609,
menos que una medición exploratoria previa (0,648). La diferencia venía solo del tratamiento del
último fragmento. Se compararon entonces 14 variantes:

| Texto | Último fragmento | 440 / 360 | 440 / 220 | 256 / 128 |
|---|---|---|---|---|
| Sin limpiar | de resto | 0,648 / 0,532 | 0,646 / 0,537 | 0,669 / 0,562 |
| Sin limpiar | alineado al final | 0,609 / 0,501 | 0,636 / 0,525 | 0,661 / 0,553 |
| Limpio | de resto | 0,609 / 0,488 | **0,669 / 0,549** | 0,627 / 0,551 |
| Limpio | alineado al final | 0,587 / 0,511 | 0,610 / 0,537 | 0,627 / 0,539 |

(MRR / nDCG@5; ventana / paso en tokens.)

- **Las 14 superan al índice anterior** (MRR 0,587 a 0,669 contra 0,558; nDCG@5 0,488 a 0,562
  contra 0,474). Esa es la conclusión firme.
- Entre variantes, las diferencias (hasta 0,08 de MRR) están dentro del ruido de 23 consultas: un
  solo cambio de posición 2 a 1 en una consulta mueve el MRR 0,022.
- Se eligió 440 / 220 con último fragmento de resto y limpieza: el paso de media ventana fue igual
  o mejor que 360 en nDCG@5 en las cuatro filas, asegura que todo pasaje de hasta 220 tokens quede
  entero en algún fragmento, y la limpieza reduce un tercio los vectores.
- **Advertencia:** al elegir la configuración mirando estas mismas consultas, los valores p de la
  sección 10.3 son optimistas. No corresponde afirmar que fragmentar supera a «truncado + título»;
  sí que no descarta texto y que no rinde peor.

### 10.5 Modelo de contexto largo (no adoptado)

En la exploración previa (mismo corpus y consultas, `docs/eval_contexto_largo_2026-11-14.json`):

| Sistema | MRR | P@5 | R@5 | nDCG@5 |
|---|---:|---:|---:|---:|
| bge-m3 truncado a 512 | 0,656 | 0,417 | 0,458 | 0,580 |
| bge-m3 nota completa (8.192 tokens) | 0,684 | 0,435 | 0,462 | 0,603 |
| bge-m3 nota completa + título | 0,691 | 0,452 | 0,512 | 0,635 |

`BAAI/bge-m3` rinde mejor (contra el índice anterior: MRR +0,133, p = 0,036; nDCG@5 +0,161,
p = 0,017), pero cambia la dimensión a 1.024, cuesta varias veces más indexar (135 s contra 16 a
36 s para las 202 notas) y obliga a rehacer la comparación de modelos de la sección 1. Queda como
trabajo futuro.

### 10.6 Limitaciones propias de esta sección

- Las de la sección 9 (23 consultas, colección chica, relevancia binaria).
- **Sesgo del pooling:** los juicios de relevancia se completaron con el top-5 de los sistemas de
  octubre. Documentos relevantes que solo recuperan los sistemas nuevos cuentan como no relevantes,
  lo que juega en contra de los sistemas nuevos.
- **Selección de la configuración** sobre las mismas consultas (sección 10.4).
- **La limpieza son tres reglas escritas a mano** para el relleno observado en noviembre de 2026.
  Si un medio cambia su plantilla hay que revisarlas.

---

## Referencias

- Buckley, C. y Voorhees, E. M. (2004). Retrieval evaluation with incomplete information. *Proceedings of SIGIR 2004*.
- Cleverdon, C. W. (1967). The Cranfield tests on index language devices. *Aslib Proceedings*, 19(6).
- Cormack, G. V., Clarke, C. L. A. y Büttcher, S. (2009). Reciprocal rank fusion outperforms Condorcet and individual rank learning methods. *Proceedings of SIGIR 2009*.
- Efron, B. y Tibshirani, R. J. (1993). *An Introduction to the Bootstrap*. Chapman & Hall.
- Järvelin, K. y Kekäläinen, J. (2002). Cumulated gain-based evaluation of IR techniques. *ACM Transactions on Information Systems*, 20(4).
- Manning, C. D., Raghavan, P. y Schütze, H. (2008). *Introduction to Information Retrieval*. Cambridge University Press. Cap. 8.
- Robertson, S. y Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and Trends in Information Retrieval*, 3(4).
- Sakai, T. (2006). Evaluating evaluation metrics based on the bootstrap. *Proceedings of SIGIR 2006*.
- Sakai, T. (2016). Topic set size design. *Information Retrieval Journal*, 19(3).
- Voorhees, E. M. (1999). The TREC-8 question answering track report. *Proceedings of TREC-8*.
- Voorhees, E. M. (2002). The philosophy of information retrieval evaluation. *CLEF 2001*, LNCS 2406.
- Voorhees, E. M. y Harman, D. K. (eds.) (2005). *TREC: Experiment and Evaluation in Information Retrieval*. MIT Press.
