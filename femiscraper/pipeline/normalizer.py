from datetime import date


def normalize_date(fecha: date | None, fecha_limite: date) -> date | None:
    if fecha is None or fecha < fecha_limite:
        return None
    return fecha
