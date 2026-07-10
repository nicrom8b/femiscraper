# Protocolo de etiquetado: clasificación binaria de relevancia temática

**Proyecto:** Sistema RAG+MCP para extracción de noticias sobre femicidios en Jujuy
**Alumno:** Jorge Justino Riera (LU 5575)
**Fecha:** 10 de julio de 2026
**Etapa:** F3 — Re-etiquetado binario del dataset (post-decisión F3b §8, reunión Dra. Gómez 2026-06-15)

---

## 1. Contexto

El clasificador de 3 clases (`femicidio`/`tentativa`/`irrelevante`) no alcanzó el criterio de calidad (F1 macro 0.653 < 0.80) por escasez de ejemplos en las clases positivas (ver `docs/clasificador-resultados-f3b.md`). En reunión con la co-directora Dra. Gómez (2026-06-15, ratificada 2026-07-10) se decidió reformular a un **clasificador binario de relevancia temática**, preservando la granularidad en una segunda capa del esquema de datos.

## 2. Esquema de dos capas

| Capa | Campo | Valores | Quién lo escribe |
|---|---|---|---|
| 1 — Relevancia | `clasificacion` | `relevante` / `irrelevante` | El clasificador binario (automático) |
| 2 — Tipo de caso | `tipo_caso` | `femicidio` / `tentativa` / `contexto` / `NULL` | Etiquetado manual / curaduría |

**Invariante:** `tipo_caso IS NOT NULL` ⟹ `clasificacion = 'relevante'`.

La capa 2 gatea la extracción NER/UFEM (solo sobre `femicidio`/`tentativa` — una marcha no tiene víctima ni agresor) y habilita estadísticas por tipo de caso.

## 3. Criterio operativo

### `relevante`

Noticias vinculadas a la temática de femicidios:

- **Casos de femicidio** (consumados) → `tipo_caso = femicidio`
- **Tentativas de femicidio** → `tipo_caso = tentativa`
- **Contexto temático** → `tipo_caso = contexto`:
  - Leyes y normativa (Ley Micaela 27.499, Ley Iara provincial 6.186, etc.)
  - Eventos, marchas y actos (Ni Una Menos, 8M, 25N, aniversarios de casos)
  - Notas por fechas significativas del calendario de género
  - Políticas públicas **nacionales y provinciales** de violencia de género
  - Cobertura del fenómeno: estadísticas, informes de observatorios, entrevistas temáticas

### `irrelevante`

Sin relación con la temática de femicidios: robos, accidentes, otros delitos, policiales generales, etc.

## 4. Casos borde

Resoluciones provisorias aplicadas durante el re-etiquetado. **Estado: pendiente de validación con la Dra. Gómez** (sesión única — llevar junto con el eval set ampliado).

| # | Caso borde | Resolución provisoria | Fundamento |
|---|---|---|---|
| 1 | Violencia de género **sin** femicidio ni tentativa (denuncias, detenciones, incumplimiento de restricción perimetral) | `relevante` / `contexto` | Es cobertura del fenómeno que el RAG debe poder recuperar; el vínculo temático es directo |
| 2 | Femicidio ocurrido **fuera de Jujuy** cubierto por un medio jujeño | Cobertura del hecho en sí → `irrelevante` (alcance del TF acotado a Jujuy, indicación de la co-directora en F1). PERO si la nota conecta con la provincia (marcha local por el caso, repercusión provincial, víctima jujeña) → `relevante` / `contexto` | El corpus documenta el fenómeno *en Jujuy*; la repercusión local del caso externo sí es parte de ese fenómeno |
| 3 | Políticas/leyes **nacionales** sin bajada provincial explícita | `relevante` / `contexto` | Resuelto por el criterio 2026-07-10: incluye explícitamente "políticas nacionales y provinciales". El marco normativo nacional aplica en Jujuy (la propia Ley Micaela es nacional) |

**Regla operativa ante la duda:** etiquetar con el mejor criterio propio y marcar la fila con `BORDE:` + justificación breve en la columna `notas` del CSV. Los casos marcados se resuelven en bloque en la sesión de validación — no frenar el re-etiquetado esperando la reunión.

### 4.1 Resoluciones sobre casos reales (primera pasada, 2026-07-10)

Durante la pasada asistida sobre `dataset_labels_binario.csv` los bordes se condensaron en **cinco preguntas de criterio**. Resoluciones del alumno:

| # | Pregunta | Casos (ids) | Resolución | Estado |
|---|---|---|---|---|
| Q1 | ¿Crímenes de odio por orientación sexual entran al corpus? | 705, 715 | **No** (provisional) → `irrelevante` | ⏳ Validar con Dra. Gómez |
| Q2 | ¿Violencia sexual no-de-pareja (explotación de menores, trata sexual) es contexto? | 84, 2413, 2543 (y valida 121, 1494) | **Sí** (provisional) → `relevante` | ⏳ Validar con Dra. Gómez |
| Q3 | ¿Muertes violentas de mujeres sin esclarecer se incluyen mientras se investigan? | 1024, 2454 | **Sí** → `relevante` (lógica de observatorio, Gómez 2023) | ✅ Resuelto |
| Q4 | ¿Violencia de pareja con víctima varón queda fuera? | 2483, 2430, 1434 | **Sí, queda fuera** → `irrelevante` | ✅ Resuelto |
| Q5 | ¿Notas temáticas internacionales en fechas significativas (8M) cuentan? | 1705 | **Sí** → `relevante` | ✅ Resuelto |

Siguen marcadas `BORDE:` en el CSV, además de Q1/Q2, las que caen bajo la regla geográfica §4#2 o carecen de móvil de género (740, 698, 743, 182, 2118, 2121, 802, 2544) — todas provisoriamente `irrelevante`, a repasar en la misma sesión.

**Resultado de la primera pasada:** 63 `relevante` (43 positivas originales + 20 rescatadas) / 335 `irrelevante`, 13 filas pendientes de validación.

## 5. Procedimiento de re-etiquetado

Universo: las **356 filas `irrelevante`** de `dataset_labels.csv` (las 42 positivas no se tocan; solo ganan `tipo_caso`).

1. **Preselección por keywords** (reduce la revisión fina): buscar en título+contenido términos como *femicidio, violencia de género, Ni Una Menos, Ley Micaela, marcha, género, restricción perimetral, denuncia*. Los hits son candidatos a `contexto`; el resto se revisa rápido para confirmar `irrelevante`.
2. **Revisión fina** de los candidatos aplicando §3 y §4.
3. **Registro en el CSV**: la columna `etiqueta` conserva los valores **granulares** (`femicidio` / `tentativa` / `contexto` / `irrelevante`) — NO se sobreescribe a binario. El trainer deriva la etiqueta binaria mapeando `{femicidio, tentativa, contexto} → relevante` al entrenar. Esto preserva `tipo_caso` sin una segunda pasada y mantiene el historial del etiquetado original.
4. **Dudosos**: prefijo `BORDE:` en `notas` (ver §4).

## 6. Criterio de éxito del clasificador binario

Propuesto 2026-07-10, **a confirmar con la dirección antes de re-entrenar** (criterio pre-registrado):

- **Principal: F1 de la clase `relevante` ≥ 0.80.** En binario desbalanceado el F1 macro se infla con la clase mayoritaria (F3b: F1(irrelevante)=0.962 en el modelo que falló el criterio) — por eso el umbral se mide sobre la clase que importa.
- **Reportar recall de `relevante` por separado**: el clasificador es la compuerta de indexación del RAG. Falso negativo = noticia irrecuperable para el sistema; falso positivo = ruido tolerable en retrieval. Ante trade-off, priorizar recall.
- F1 macro se reporta como métrica secundaria (comparabilidad con F3b).

## 7. Reproducibilidad

No se calcula acuerdo inter-anotador (kappa de Cohen): no hay presupuesto de tiempo de la co-directora para un segundo etiquetado independiente (decisión 2026-07-10). Mitigación:

1. Este protocolo (criterio operativo + casos borde con fundamento) se cita en el informe como garantía de reproducibilidad por protocolo explícito.
2. Opcional: consistencia intra-anotador — re-etiquetar ~30 filas al azar semanas después, sin ver las etiquetas originales, y reportar el acuerdo.

## 8. Registro de decisiones

| Fecha | Decisión |
|---|---|
| 2026-06-15 | Reformulación a binario + esquema de dos capas (reunión Dra. Gómez) — F3b §8 |
| 2026-07-10 | Ratificación de la decisión; criterio operativo §3; casos borde §4; F1(relevante) ≥ 0.80 propuesto; kappa descartado |
| pendiente | Validación de casos borde y criterio F1 con la Dra. Gómez / dirección |
