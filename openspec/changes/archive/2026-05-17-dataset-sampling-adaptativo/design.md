## Context

El sampler de `dataset-sampling` (archivado 2026-05-17) funciona pero diverge del spec maestro de F3 actualizado el mismo día (`docs/Mordor/Fases TF/openspec/specs/dataset-sampling.md`). El spec maestro formaliza dos puntos:

1. La estrategia de muestreo es **adaptativa por fuente**: cuando `count < N` se toman todos, no es excepción.
2. El default `--n=48` es **deliberado**: justificado por el piso de ~40 ejemplos de la clase minoritaria `tentativa` para fine-tuning de BERT.

El código actual:
- Default `n=30` (no alineado).
- Trata el caso `count < N` como `warning`, contradiciendo: *"el log debe ser INFO con la marca clara, no WARNING"*.
- `SampleResult.por_fuente` es un `dict[str, int]` que pierde la información de "disponibles vs muestreados" que el spec exige (`FuenteStats`).

Este change realinea el código con el spec maestro. No introduce nueva funcionalidad; refactoriza la salida para que la semántica del sampler coincida con la documentada.

## Goals / Non-Goals

**Goals:**
- Default `--n=48` y `DatasetSampler(n=48)`.
- `SampleResult` con la forma del spec maestro (`FuenteStats` por fuente, `fuentes_chicas: list[str]`).
- Output del CLI siguiendo el formato del spec.
- Smoke test que valide el resultado total esperado contra el corpus actual.

**Non-Goals:**
- Importar el CSV etiquetado de vuelta a la BD (pertenece a F3).
- Soportar cuotas heterogéneas por fuente (`--cuotas`). El spec maestro no lo pide y el caso de uso queda cubierto por la estrategia adaptativa con `--n=48`.
- Cambiar la firma del repository (`muestrear_fuente`). Sigue intacta.
- Migración de consumidores externos: no hay (notebooks de F3 aún no se construyeron).

## Decisions

### Mantener `NoticiaRepository`, no `Session` directa

**Decisión:** Conservar la inyección de `NoticiaRepository` que estableció el change anterior (`dataset-sampling`).

**Alternativa considerada:** El spec maestro escribe `DatasetSampler.__init__(self, session: Session, ...)` en la sección "Interfaz del módulo". Adoptar `Session` directa.

**Rationale:** La regla del proyecto (`openspec/specs/storage.md`) prohíbe acceso directo a tablas desde fases F2–F6: *"Toda fase del sistema (F2 scraping, F3 NLP, F4 embedding, F5 RAG, F6 MCP) accede a los datos exclusivamente a través de `NoticiaRepository`"*. El spec maestro de F3 fue redactado sin tener en mente esa regla; la regla del proyecto prevalece y el sampler ya está construido sobre `NoticiaRepository`. Se documentará la divergencia en el comentario del módulo para futuros lectores del spec maestro.

### `SampleResult.por_fuente` como `list[FuenteStats]`

**Decisión:** Reemplazar `por_fuente: dict[str, int]` por `por_fuente: list[FuenteStats]` siguiendo exactamente el dataclass del spec maestro:

```python
@dataclass
class FuenteStats:
    fuente: str
    disponibles: int   # total en BD
    muestreados: int   # incluidos en el sample
    todas: bool        # True si muestreados == disponibles y disponibles < n_solicitado
```

**Rationale:** Conserva la información necesaria para el output del CLI (`"32 (todas las disponibles)"`) y permite a notebooks futuros derivar estadísticas sin re-consultar la BD. La lista (en lugar de dict) preserva el orden de fuentes para output determinista.

**Cómo obtener `disponibles`:** agregar un método al repository, `NoticiaRepository.contar_por_fuente(fuente) -> int`, y llamarlo una vez por fuente desde `sample()`. Una sola query por fuente — costo despreciable.

### "Fuentes chicas" como info, no warning

**Decisión:**
- Eliminar el atributo `warnings: list[str]` de `SampleResult`.
- Agregar `fuentes_chicas: list[str]` con la misma información (fuentes donde `muestreados < n_solicitado`), pero con nombre semánticamente neutral.
- En el CLI, las fuentes chicas se imprimen con sufijo `"(todas las disponibles)"` en lugar de `⚠`, y la sección final lista el resumen.

**Alternativa considerada:** Conservar `warnings` y solo cambiar el ícono en el output.

**Rationale:** El spec maestro es explícito: *"Tomar todas las noticias de una fuente cuando tiene menos de N es comportamiento esperado y deseado [...]. El log debe ser INFO con la marca clara, no WARNING."* El renombrado refleja la intención. Eliminar el campo `warnings` es BREAKING para consumidores; no hay ninguno todavía, así que ahora es el mejor momento.

### Default `--n=48`

**Decisión:** Cambiar default tanto en `argparse` (`main.py`) como en el constructor `DatasetSampler(n=48)`.

**Rationale:** El spec maestro justifica el número con un cálculo concreto: con `n=30` solo se cubren ~27 ejemplos de la clase minoritaria — insuficiente. Con `n=48` se llega a ~40, piso recomendado. Cambiar ambos defaults mantiene coherencia: cualquier consumidor que use el sampler programáticamente sin pasar `n` obtiene el mismo número que el CLI.

### Test de corpus real

**Decisión:** Agregar `test_sample_total_corpus_actual` que poblará el fixture con los conteos reales por fuente (todojujuy: 595, somosjujuy: 337, …, jujuynoticias: 13) y verificará que `sample(n=48)` produce entre 390 y 410 artículos.

**Rationale:** Es el ejemplo concreto del spec maestro (`~398 artículos`). Si en el futuro alguien cambia el cálculo o el default `n`, este test falla con un mensaje claro.

## Risks / Trade-offs

- **BREAKING change en `SampleResult`** → No hay consumidores externos hoy, pero queda como nota en el changelog para futuras refactorizaciones de F3.
- **Default `--n=48` cambia el comportamiento por defecto del CLI.** Si alguien ya tenía un script con `sample` sin `--n` esperando 30, ahora obtiene 48. → Mitigación: documentar en el CHANGELOG / mensaje de migración del archive. Riesgo bajo: el sampler tiene 1 día de vida.
- **`contar_por_fuente` agrega una query por fuente** (10 queries vs 1). → Despreciable: son COUNT con índice por fuente.
- **Divergencia del spec maestro respecto a `Session` vs `NoticiaRepository`** → Mitigación: documentar la divergencia en el módulo y en este design.md. El spec del proyecto (`storage.md`) tiene precedencia.
