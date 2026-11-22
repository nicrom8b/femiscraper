import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import AbstractContextManager
from dataclasses import dataclass, field

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from femiscraper.pipeline.cleaner import clean_text
from femiscraper.pipeline.normalizer import normalize_date
from femiscraper.scrapers.base import BaseScraper
from femiscraper.storage.repository import GuardarResult, NoticiaRepository

logger = logging.getLogger(__name__)


SessionFactory = Callable[[], AbstractContextManager[Session]]

# Cada cuántos artículos persistir durante un scrape. Sin esto, un error al final
# de una corrida larga (backfill) perdería todo lo recorrido por el rollback.
_COMMIT_CADA = 200


@dataclass
class ScrapeStats:
    fuente: str
    guardadas: int = field(default=0)
    duplicadas: int = field(default=0)
    invalidas: int = field(default=0)
    # Tipo y mensaje de la excepción si el scraper falló; None si terminó bien.
    error: str | None = field(default=None)


class ScraperRunner:
    def __init__(
        self,
        scrapers: list[BaseScraper],
        session_factory: SessionFactory,
        max_workers: int | None = None,
    ) -> None:
        self._scrapers = scrapers
        self._session_factory = session_factory
        self._max_workers = (
            max_workers if max_workers is not None else max(1, len(scrapers))
        )

    def run(self) -> list[ScrapeStats]:
        results: list[ScrapeStats] = []
        if not self._scrapers:
            return results
        with ThreadPoolExecutor(max_workers=self._max_workers) as executor:
            futures = {
                executor.submit(self._run_scraper, scraper): scraper
                for scraper in self._scrapers
            }
            for future in as_completed(futures):
                scraper = futures[future]
                try:
                    stats = future.result()
                except Exception as exc:
                    logger.exception(
                        "Error inesperado en future del scraper %s", scraper.fuente
                    )
                    stats = ScrapeStats(fuente=scraper.fuente, error=f"{type(exc).__name__}: {exc}")
                results.append(stats)
        return results

    def _run_scraper(self, scraper: BaseScraper) -> ScrapeStats:
        stats = ScrapeStats(fuente=scraper.fuente)
        try:
            with self._session_factory() as session:
                repo = NoticiaRepository(session)
                try:
                    self._scrape_into(scraper, repo, stats)
                except SQLAlchemyError:
                    raise
                except Exception as exc:
                    # Falló el scraper (red, HTML), no la base: lo ya guardado
                    # vale y se confirma. Antes se descartaba todo el recorrido
                    # y el conteo de `guardadas` mentía.
                    logger.exception("Error ejecutando scraper %s", scraper.fuente)
                    stats.error = f"{type(exc).__name__}: {exc}"
                session.commit()
        except Exception as exc:
            logger.exception("Error ejecutando scraper %s", scraper.fuente)
            stats.error = f"{type(exc).__name__}: {exc}"
        logger.info(
            "[%s] guardadas=%d duplicadas=%d invalidas=%d",
            stats.fuente, stats.guardadas, stats.duplicadas, stats.invalidas,
        )
        return stats

    def _scrape_into(
        self,
        scraper: BaseScraper,
        repo: NoticiaRepository,
        stats: ScrapeStats,
    ) -> None:
        procesados = 0
        for raw in scraper.scrape(repo=repo):
            raw.contenido = clean_text(raw.contenido)
            raw.titulo = clean_text(raw.titulo)
            fecha = normalize_date(raw.fecha, scraper.piso, scraper.fecha_hasta)
            if fecha is None:
                stats.invalidas += 1
                continue
            raw.fecha = fecha
            result, _ = repo.guardar(raw)
            if result == GuardarResult.GUARDADA:
                stats.guardadas += 1
            elif result == GuardarResult.DUPLICADA:
                stats.duplicadas += 1
            else:
                stats.invalidas += 1
            procesados += 1
            if procesados % _COMMIT_CADA == 0:
                repo.commit()
