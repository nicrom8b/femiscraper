# ADR 0002: Modelos de decisión (Jev, Laya) como alternativa para la capa 1

## Estado

Diferida — 2026-10-12. Se mantiene TF-IDF + regresión logística. Queda como investigación futura;
no se adopta durante el cierre del TF.

## Contexto

La capa 1 decide si una noticia es `relevante` para el observatorio. Es la compuerta de todo el
sistema: lo que descarta no llega a la capa 2 ni al índice RAG.

```
  ~40 noticias/día
        │
        ▼
 ┌──────────────────┐   irrelevante (≈85 %)
 │  CAPA 1          │──────────────────────────▶  descartada para siempre
 │  TF-IDF + LR     │                             (nadie la vuelve a mirar)
 │  umbral 0,45     │
 └────────┬─────────┘
          │ relevante (≈15 %)
          ▼
 ┌──────────────────┐   no_aplica (≈40 %)
 │  CAPA 2          │──────────────────────────▶  sale del índice
 │  DeepSeek (LLM)  │
 └────────┬─────────┘
          ▼
       índice RAG ──▶ chatbot
```

Estado de la capa 1 (ver `docs/clasificador-resultados-f3b.md` y `docs/calibracion-umbral.md`):

- TF-IDF (1-2 gramas) + regresión logística, umbral 0,45 elegido para priorizar recall.
- Entrenada con 398 noticias etiquetadas a mano, **70 relevantes**.
- **F1(`relevante`) = 0,806 ± 0,103** por validación cruzada anidada; AUC-PR 0,886.
- Costo $0, milisegundos por noticia, sin GPU.

Sus debilidades:

1. **Precisión:** la capa 2 rechaza alrededor del 40 % de lo que la capa 1 deja pasar (39,4 % en la
   corrida de agosto, 43 % en la de septiembre).
2. **Varianza:** el ± 0,103 refleja la falta de datos (70 positivos) más que el algoritmo.
3. **Falsos negativos invisibles:** lo que la capa 1 descarta nunca se vuelve a mirar. Hoy no se
   sabe cuántos casos reales se pierden ahí.

En 2026 aparecieron modelos "System One": no generan texto, responden preguntas tipadas (sí/no,
elegir una opción, un puntaje) con probabilidades calibradas, y el criterio se da en la pregunta
en vez de entrenarse. Encajan con lo que hace la capa 1.

## Alternativas evaluadas (en papel, 2026-10-12)

| | **Jev 1.13** (TypeSafe) | **Laya multilingüe** (ConvAI) | **TF-IDF + LR** (actual) |
|---|---|---|---|
| Qué es | API cerrada y hospedada | Modelo abierto (Apache 2.0), mmBERT-base, 322M parámetros | Modelo clásico entrenado por nosotros |
| Cómo aprende el criterio | Sin entrenamiento: instrucciones y criterios en la pregunta. No se puede ajustar con datos propios | Sin entrenamiento, pero los autores reportan checkpoints base **cerca del azar** en decisiones tipadas sin ajuste fino | Ejemplos etiquetados |
| Español | "Manejado, pero no igual de bien" que el inglés; recomiendan probar | Más de 100 idiomas (45 de 51 usables en su benchmark); el checkpoint raíz es solo inglés | El que le enseñamos |
| Dónde corre | Servidores de TypeSafe (`POST /v1/systemone`) | Nuestro server, por CPU: 193–464 ms por pregunta (Mordor no tiene GPU) | Nuestro server |
| Costo de inferencia | $0,042 por millón de tokens de entrada; salida gratis | $0 | $0 |
| Límites | 64k tokens por request; 100k tokens/s y 80 requests/s | Contexto 1024 por defecto (hasta 8k) | — |
| Madurez | Versión 1.13, con limitaciones documentadas | **v0.3**: el sí/no puede "seguir las etiquetas y no el estado" (issue #156); checkpoint en inglés sobreconfiado | Probado en nuestros datos |
| Riesgos | Pierde precisión con texto largo y ruidoso ("context rot"); acceso a la API con lista de espera desde el 2026-09-15 (fuentes de terceros, sin confirmar) | Agrega torch a la imagen que corra `classify`, hoy `batch`, liviana a propósito (ADR 0001) | Pocos datos |

La comparación que publica Laya contra Jev (ECE 0,081 contra 0,246; Jev mejor en Banking77) es de
sus propios autores, en inglés y sobre benchmarks genéricos. No prueba nada para noticias policiales
en español con un criterio de género específico.

### Costos estimados para nuestro volumen

Una noticia promedio tiene ~2.200 caracteres: ~600 tokens de texto más ~300 de pregunta ≈ 900 tokens.

| | Jev | Laya (CPU) |
|---|---|---|
| Diario (~40 noticias) | ~36k tokens ≈ $0,0015 | ~20 s de CPU |
| Mensual | ≈ $0,05 | despreciable |
| Corpus completo (5.185) | ~4,7M tokens ≈ $0,20 | ~35–40 min de CPU |
| Experimento sobre las 398 etiquetadas | ~0,36M tokens ≈ $0,015 | ~3 min |

**El costo de inferencia es despreciable en ambos casos.** El costo real es de tiempo, de acceso a la
API (Jev), de peso de imagen (Laya) y de impacto en los resultados del TF.

## Decisión

**Diferir.** No se cambia la capa 1 durante el cierre del TF:

- El F1 0,806 de la capa 1 es un resultado central del informe. Cambiar la capa 1 obliga a rehacer
  su evaluación **y** la de la capa 2, que recibe lo que la capa 1 le pasa.
- Ninguno de los dos modelos publica resultados en español para esta tarea: adoptarlo sin un
  experimento sería una apuesta.

## Cómo retomarlo: tres caminos, de menor a mayor riesgo

### A. Auditar los descartes de la capa 1 (recomendado primero)

Usar Jev o Laya como segunda opinión sobre las ~3.600 noticias que la capa 1 marcó `irrelevante`,
y mandar las que parezcan casos a la vista de revisión del staff (pestaña "Descartadas", change
`staff-revision-capa2`). No cambia el sistema y **mide por primera vez cuántos casos pierde la capa
1**. Estimado: ~1 día, ~$0,15 con Jev.

### B. Experimento comparativo, sin tocar producción

1. Escribir la pregunta a partir de `docs/protocolo-etiquetado-binario.md` y las resoluciones de
   casos borde Q1–Q5, **antes** de mirar resultados, para no ajustarla al set de prueba.
2. Correr Jev y Laya multilingüe sobre las 398 noticias etiquetadas, con los mismos cortes de la
   validación cruzada de la capa 1.
3. Medir lo mismo que se midió para la capa 1: F1(`relevante`), AUC-PR, recall al umbral elegido,
   y calibración (ECE).
4. Opcional: combinar señales (score de la LR + probabilidad de Jev) como features.

Estimado: 1–1,5 días, menos de $0,05.

### C. Reemplazar la capa 1 en producción

Solo si B muestra una mejora clara. Integración en `classify`, decisión de imagen (`batch` o
`serve`), re-clasificación del corpus y re-evaluación de capa 1 y capa 2. Estimado: 3–4 días.

## Criterios para retomar

- El TF está entregado, o el experimento B entra en el informe como "alternativas evaluadas".
- Hay acceso confirmado a la API de Jev, o Laya supera la v0.3 con los issues #156 y #185 resueltos.
- Para adoptar C: F1(`relevante`) ≥ 0,806 con menor varianza, **y** recall igual o mayor (la capa
  1 prioriza no perder casos), medido sobre el mismo set y los mismos cortes.

## Referencias

- Laya: https://huggingface.co/convaiinnovations/laya
- TypeSafe, modelos (Jev 1.13, precios, límites, idiomas): https://docs.typesafe.ai/models.md
- TypeSafe, limitaciones conocidas de Jev 1.13: https://docs.typesafe.ai/model-jaggedness/jev-1.13.md
- ADR 0001 (imágenes `batch` y `serve`)
