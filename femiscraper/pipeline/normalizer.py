from datetime import date


def normalize_date(
    fecha: date | None,
    fecha_limite: date,
    fecha_hasta: date | None = None,
) -> date | None:
    if fecha is None or fecha < fecha_limite:
        return None
    if fecha_hasta is not None and fecha > fecha_hasta:
        return None
    return fecha
