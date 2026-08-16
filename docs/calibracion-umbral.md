# Calibración del umbral — clasificador binario

Dataset: `dataset_labels_binario.csv` · columna `Clasificador Binario` · 398 documentos (70 `relevante`, prevalencia 0.176)
CV: StratifiedKFold(5, shuffle, seed=42) · barrido 0.20–0.70 paso 0.05

## 1. Discriminación (independiente del umbral)

| Métrica | Valor |
|---|---:|
| AUC-PR (average precision) | **0.886** |
| AUC-PR de referencia (azar = prevalencia) | 0.176 |
| Lift sobre el azar | 5.04× |
| ROC-AUC | 0.959 |

> Estas métricas no dependen de dónde se corte: miden si el ranking de `P(relevante)` separa las clases. Responden "¿el modelo discrimina?" por separado de "¿dónde conviene cortar?".

## 2. Barrido de umbral (procedimiento de F3b §10.2)

| Umbral | P(relevante) | R(relevante) | F1(relevante) | |
|---:|---:|---:|---:|:--|
| 0.20 | 0.176 | 1.000 | 0.299 |  |
| 0.25 | 0.186 | 1.000 | 0.314 |  |
| 0.30 | 0.258 | 1.000 | 0.411 |  |
| 0.35 | 0.406 | 0.957 | 0.570 |  |
| 0.40 | 0.612 | 0.900 | 0.728 |  |
| 0.45 | 0.792 | 0.814 | 0.803 | máx. · **default actual** |
| 0.50 | 0.930 | 0.571 | 0.708 |  |
| 0.55 | 1.000 | 0.414 | 0.586 |  |
| 0.60 | 1.000 | 0.286 | 0.444 |  |
| 0.65 | 1.000 | 0.200 | 0.333 |  |
| 0.70 | 1.000 | 0.129 | 0.228 |  |

Máximo del barrido: **F1(relevante) = 0.803 con umbral 0.45**.

> [!warning] Este número es optimista
> El umbral se elige maximizando la misma métrica que después se reporta, sobre las mismas predicciones. No es una estimación de generalización.

## 3. Estimación honesta — CV anidada

El umbral se calibra en un fold **interno** (solo con datos de entrenamiento) y se evalúa sobre el fold externo intacto.

| Métrica | Valor |
|---|---:|
| **F1(relevante) anidado** | **0.806** ± 0.103 |
| Precisión(relevante) | 0.798 |
| Recall(relevante) | 0.814 |
| Optimismo del barrido ingenuo | -0.003 |

Umbral elegido por cada fold externo: 0.45, 0.45, 0.45, 0.45, 0.45  → **estable**

F1 por fold externo: 0.857, 0.857, 0.857, 0.600, 0.857

## 4. Veredicto contra el criterio del TF

Criterio (F3b §9.4): **F1(`relevante`) ≥ 0.80**

- Barrido ingenuo: 0.803 ✅
- CV anidada (honesto): 0.806 ✅
