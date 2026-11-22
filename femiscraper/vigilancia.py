"""Vigilancia de las fuentes: avisos cuando un medio deja de traer notas.

Un umbral fijo no sirve: los medios grandes guardan notas todos los días y los
chicos tienen huecos normales de 10 a 22 días (medido el 2026-11-22). El umbral
de cada medio sale de su propio historial: el doble del p90 de sus huecos entre
días con notas, con un mínimo.
"""
from __future__ import annotations

from datetime import date
from math import ceil

VENTANA_DIAS = 90
MIN_HUECOS = 5


def _p90(valores: list[int]) -> float:
    orden = sorted(valores)
    pos = 0.9 * (len(orden) - 1)
    bajo = int(pos)
    alto = min(bajo + 1, len(orden) - 1)
    return orden[bajo] + (orden[alto] - orden[bajo]) * (pos - bajo)


def umbral_fuente(dias: list[date], *, minimo: int, hoy: date | None = None) -> int:
    """Días sin notas que se toleran para un medio: max(minimo, 2 × p90 de sus huecos)."""
    dias = sorted(set(dias))
    huecos = [(b - a).days for a, b in zip(dias, dias[1:])]
    if len(huecos) < MIN_HUECOS:
        return minimo
    return max(minimo, ceil(2 * _p90(huecos)))


def avisos_fuentes(
    fuentes: list[str],
    dias_por_fuente: dict[str, list[date]],
    errores: dict[str, str],
    *,
    hoy: date,
    minimo: int,
) -> list[str]:
    """Un aviso por medio con el scraper caído o sin notas nuevas más allá de su umbral."""
    avisos = []
    for fuente in fuentes:
        if fuente in errores:
            avisos.append(f"{fuente}: el scraper falló ({errores[fuente]})")
            continue
        dias = dias_por_fuente.get(fuente)
        if not dias:
            avisos.append(f"{fuente}: sin notas guardadas en los últimos {VENTANA_DIAS} días")
            continue
        ultimo = max(dias)
        hueco = (hoy - ultimo).days
        umbral = umbral_fuente(dias, minimo=minimo, hoy=hoy)
        if hueco > umbral:
            avisos.append(
                f"{fuente}: sin notas nuevas desde {ultimo.isoformat()} ({hueco} días; umbral {umbral})"
            )
    return avisos
