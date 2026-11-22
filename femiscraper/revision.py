"""Indicadores y exportación de la revisión humana de la capa 2 (revisar-capa2).

Funciones puras sobre las filas de `revisiones_capa2`: el CLI las lee de la base
y acá solo se cuenta.

La tasa de rechazos erróneos se calcula **solo** sobre la muestra aleatoria: la
cola priorizada empieza por los rechazos más probables de ser un error, así que
su tasa está sesgada hacia arriba y se informa aparte.
"""
from __future__ import annotations

import csv
from collections import Counter
from math import comb
from pathlib import Path

# Set dorado v1: las 73 sobre las que se midieron los F1 del informe. Congelado.
SET_DORADO_V1 = "dataset_tipo_caso.csv"
COLUMNAS_SET_DORADO = ["id", "fuente", "fecha", "url", "titulo", "contenido", "tipo_caso", "notas"]
ORIGENES = ("muestra_aleatoria", "cola_priorizada", "puntual")


def _cdf(k: int, n: int, p: float) -> float:
    return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))


def _biseccion(cumple, iteraciones: int = 60) -> float:
    """Mayor p en [0, 1] con `cumple(p)` verdadero (cumple es monótona decreciente)."""
    lo, hi = 0.0, 1.0
    for _ in range(iteraciones):
        medio = (lo + hi) / 2
        if cumple(medio):
            lo = medio
        else:
            hi = medio
    return lo


def clopper_pearson(k: int, n: int, alfa: float = 0.05) -> tuple[float | None, float | None]:
    """Intervalo exacto (Clopper-Pearson) para una proporción k/n."""
    if n == 0:
        return None, None
    inferior = 0.0 if k == 0 else _biseccion(lambda p: 1 - _cdf(k - 1, n, p) < alfa / 2)
    superior = 1.0 if k == n else _biseccion(lambda p: _cdf(k, n, p) > alfa / 2)
    return inferior, superior


def _ultima_por_nota(revisiones) -> list:
    ultima = {}
    for r in sorted(revisiones, key=lambda r: r.id):
        ultima[r.noticia_id] = r
    return list(ultima.values())


def indicadores(revisiones, *, dudas: int, relevantes: int) -> dict:
    """Dudas, rechazos revisados por origen (con tasa e IC) y matriz anterior × nuevo."""
    vigentes = _ultima_por_nota(revisiones)
    rechazos = {}
    for origen in ORIGENES:
        del_origen = [
            r for r in vigentes if r.origen == origen and r.tipo_caso_anterior == "no_aplica"
        ]
        devueltos = sum(1 for r in del_origen if r.tipo_caso_nuevo != "no_aplica")
        n = len(del_origen)
        rechazos[origen] = {
            "revisados": n,
            "devueltos": devueltos,
            "confirmados": n - devueltos,
            "tasa_erroneos": devueltos / n if n else None,
            "ic95": clopper_pearson(devueltos, n),
            "semillas": sorted({r.semilla for r in del_origen if r.semilla is not None}),
        }
    matriz = Counter(
        (r.tipo_caso_anterior or "sin_tipo", r.tipo_caso_nuevo or "sin_tipo") for r in vigentes
    )
    return {
        "dudas": {
            "dudas": dudas,
            "relevantes": relevantes,
            "proporcion": dudas / relevantes if relevantes else None,
        },
        "rechazos": rechazos,
        "matriz": dict(matriz),
        "revisiones": len(revisiones),
        "notas_revisadas": len(vigentes),
    }


def _pct(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.1f} %"


def format_indicadores(ind: dict) -> str:
    d = ind["dudas"]
    lineas = [
        f"Dudas: {d['dudas']} de {d['relevantes']} relevantes ({_pct(d['proporcion'])})",
        f"Revisiones: {ind['revisiones']} sobre {ind['notas_revisadas']} notas",
        "",
        "Rechazos revisados (devueltos = rechazos erróneos):",
    ]
    for origen in ORIGENES:
        r = ind["rechazos"][origen]
        lo, hi = r["ic95"]
        extra = ""
        if origen == "muestra_aleatoria" and r["revisados"]:
            extra = f"  tasa {_pct(r['tasa_erroneos'])} (IC 95 % {_pct(lo)} a {_pct(hi)})"
            if r["semillas"]:
                extra += f"  semillas {r['semillas']}"
        elif origen == "cola_priorizada" and r["revisados"]:
            extra = "  (sesgada: no es una tasa del modelo)"
        lineas.append(
            f"  {origen:<18} revisados {r['revisados']:>4}  devueltos {r['devueltos']:>4}"
            f"  confirmados {r['confirmados']:>4}{extra}"
        )
    if ind["matriz"]:
        lineas += ["", "Matriz anterior → nuevo:"]
        for (antes, despues), n in sorted(ind["matriz"].items()):
            lineas.append(f"  {antes:<10} → {despues:<10} {n:>4}")
    return "\n".join(lineas)


def exportar_correcciones(filas, salida: str | Path) -> int:
    """Escribe las correcciones en el formato del set dorado, en un archivo aparte.

    `filas`: objetos con id, fuente, fecha, url, titulo, contenido, tipo_caso y
    nota. Nunca escribe sobre el set dorado v1.
    """
    salida = Path(salida)
    if salida.name == SET_DORADO_V1:
        raise ValueError(
            f"{SET_DORADO_V1} es el set dorado v1 congelado (las 73 de los F1 del informe): "
            "exportá las correcciones a otro archivo"
        )
    with open(salida, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(COLUMNAS_SET_DORADO)
        for x in filas:
            w.writerow([x.id, x.fuente, x.fecha, x.url, x.titulo, x.contenido, x.tipo_caso, x.nota or ""])
    return len(filas)
