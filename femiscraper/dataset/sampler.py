import csv
from dataclasses import dataclass, field
from pathlib import Path

from femiscraper.storage.models import Noticia
from femiscraper.storage.repository import NoticiaRepository

_FUENTES_DEFAULT = (
    "eltribuno",
    "elsubmarino",
    "jujuyaldia",
    "jujuyalmomento",
    "jujuynoticias",
    "portaldelnorte",
    "pregon",
    "quepasajujuy",
    "somosjujuy",
    "todojujuy",
)

_CSV_COLUMNS = ["id", "fuente", "fecha", "url", "titulo", "contenido", "etiqueta", "notas"]
_CONTENIDO_MAX = 1000


@dataclass
class FuenteStats:
    fuente: str
    disponibles: int
    muestreados: int
    todas: bool


@dataclass
class SampleResult:
    total: int
    por_fuente: list[FuenteStats]
    fuentes_chicas: list[str] = field(default_factory=list)


class DatasetSampler:
    def __init__(
        self,
        repository: NoticiaRepository,
        n: int = 48,
        seed: int = 42,
    ) -> None:
        self._repo = repository
        self._n = n
        self._seed = seed
        self._stats_pending: list[FuenteStats] = []
        self._fuentes_chicas: list[str] = []

    def sample(self, fuente: str | None = None) -> list[Noticia]:
        self._stats_pending = []
        self._fuentes_chicas = []
        fuentes = [fuente] if fuente is not None else list(_FUENTES_DEFAULT)
        result: list[Noticia] = []
        for f in fuentes:
            disponibles = self._repo.contar_por_fuente(f)
            batch = self._repo.muestrear_fuente(f, self._n, self._seed)
            todas = len(batch) < self._n
            stats = FuenteStats(
                fuente=f,
                disponibles=disponibles,
                muestreados=len(batch),
                todas=todas,
            )
            self._stats_pending.append(stats)
            if todas:
                self._fuentes_chicas.append(f)
            result.extend(batch)
        return result

    def export_csv(self, noticias: list[Noticia], output: Path) -> SampleResult:
        sorted_noticias = sorted(
            noticias,
            key=lambda n: (n.fuente, -n.fecha.toordinal()),
        )
        with output.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh, quoting=csv.QUOTE_ALL)
            writer.writerow(_CSV_COLUMNS)
            for n in sorted_noticias:
                writer.writerow([
                    n.id,
                    n.fuente,
                    n.fecha.isoformat(),
                    n.url,
                    n.titulo,
                    (n.contenido or "")[:_CONTENIDO_MAX],
                    "",
                    "",
                ])
        return SampleResult(
            total=len(noticias),
            por_fuente=list(self._stats_pending),
            fuentes_chicas=list(self._fuentes_chicas),
        )
