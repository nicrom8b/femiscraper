import argparse
import logging
import sys
from pathlib import Path

from sqlalchemy import func, select

from femiscraper.config import settings
from femiscraper.scrapers.elsubmarino import ElSubmarinoScraper
from femiscraper.scrapers.eltribuno import ElTribunoScraper
from femiscraper.scrapers.jujuyaldia import JujuyAlDiaScraper
from femiscraper.scrapers.jujuyalmomento import JujuyAlMomentoScraper
from femiscraper.scrapers.jujuynoticias import JujuyNoticiasScraper
from femiscraper.scrapers.portaldelnorte import PortalDelNorteScraper
from femiscraper.scrapers.pregon import PregonScraper
from femiscraper.scrapers.quepasajujuy import QuePasaJujuyScraper
from femiscraper.scrapers.runner import ScraperRunner
from femiscraper.scrapers.somosjujuy import SomosJujuyScraper
from femiscraper.scrapers.todojujuy import TodoJujuyScraper
from femiscraper.storage.db import SessionLocal
from femiscraper.storage.models import Noticia

logging.basicConfig(
    level=settings.LOG_LEVEL,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

_SCRAPER_FACTORIES = {
    "eltribuno": ElTribunoScraper,
    "elsubmarino": ElSubmarinoScraper,
    "jujuyaldia": JujuyAlDiaScraper,
    "jujuyalmomento": JujuyAlMomentoScraper,
    "jujuynoticias": JujuyNoticiasScraper,
    "portaldelnorte": PortalDelNorteScraper,
    "pregon": PregonScraper,
    "quepasajujuy": QuePasaJujuyScraper,
    "somosjujuy": SomosJujuyScraper,
    "todojujuy": TodoJujuyScraper,
}


def _build_scrapers(fuentes: list[str]):
    kwargs = dict(
        fecha_limite=settings.FECHA_LIMITE,
        delay_articulo=settings.DELAY_ARTICULO,
        delay_pagina=settings.DELAY_PAGINA,
    )
    return [_SCRAPER_FACTORIES[f](**kwargs) for f in fuentes]


def cmd_scrape(args: argparse.Namespace) -> None:
    if args.fuente:
        if args.fuente not in _SCRAPER_FACTORIES:
            print(
                f"Fuente desconocida: '{args.fuente}'. "
                f"Válidas: {', '.join(sorted(_SCRAPER_FACTORIES))}",
                file=sys.stderr,
            )
            sys.exit(1)
        fuentes = [args.fuente]
    else:
        fuentes = list(_SCRAPER_FACTORIES)

    scrapers = _build_scrapers(fuentes)

    runner = ScraperRunner(scrapers, SessionLocal)
    stats_list = runner.run()

    print(f"\n{'Fuente':<20} {'Guardadas':>10} {'Duplicadas':>12} {'Inválidas':>10}")
    print("-" * 56)
    totales = [0, 0, 0]
    for s in stats_list:
        print(f"{s.fuente:<20} {s.guardadas:>10} {s.duplicadas:>12} {s.invalidas:>10}")
        totales[0] += s.guardadas
        totales[1] += s.duplicadas
        totales[2] += s.invalidas
    print("-" * 56)
    print(f"{'TOTAL':<20} {totales[0]:>10} {totales[1]:>12} {totales[2]:>10}")


def cmd_sample(args: argparse.Namespace) -> None:
    if args.fuente and args.fuente not in _SCRAPER_FACTORIES:
        print(
            f"Fuente desconocida: '{args.fuente}'. "
            f"Válidas: {', '.join(sorted(_SCRAPER_FACTORIES))}",
            file=sys.stderr,
        )
        sys.exit(1)

    from femiscraper.dataset.sampler import DatasetSampler
    from femiscraper.storage.repository import NoticiaRepository

    with SessionLocal() as session:
        repo = NoticiaRepository(session)
        sampler = DatasetSampler(repo, n=args.n, seed=args.seed)
        noticias = sampler.sample(fuente=args.fuente)
        output = Path(args.output)
        result = sampler.export_csv(noticias, output)

    print("Sampling completado")
    print(f"  Total artículos: {result.total}")
    print("  Por fuente:")
    for stats in result.por_fuente:
        suffix = "  (todas las disponibles)" if stats.todas else ""
        print(f"    {stats.fuente:<20} {stats.muestreados}{suffix}")
    if result.fuentes_chicas:
        print(f"  Fuentes chicas (< {args.n} disponibles): {', '.join(result.fuentes_chicas)}")
    print(f"  Archivo: {output}")


def cmd_stats(args: argparse.Namespace) -> None:
    with SessionLocal() as session:
        rows = session.execute(
            select(
                Noticia.fuente,
                func.count().label("total"),
                func.min(Noticia.fecha).label("oldest"),
                func.max(Noticia.fecha).label("newest"),
            )
            .group_by(Noticia.fuente)
            .order_by(func.count().desc())
        ).all()

    if not rows:
        print("No hay noticias registradas.")
        return

    print(f"\n{'Fuente':<20} {'Total':>8} {'Oldest':>12} {'Newest':>12}")
    print("-" * 56)
    for fuente, total, oldest, newest in rows:
        print(f"{fuente:<20} {total:>8} {str(oldest):>12} {str(newest):>12}")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="femiscraper",
        description="Extractor de noticias sobre femicidios en Jujuy",
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    p_scrape = sub.add_parser("scrape", help="Ejecutar scraping")
    group = p_scrape.add_mutually_exclusive_group(required=True)
    group.add_argument("--fuente", metavar="ID", help="Scraper a ejecutar")
    group.add_argument("--all", action="store_true", help="Ejecutar todos los scrapers")
    p_scrape.set_defaults(func=cmd_scrape)

    p_sample = sub.add_parser("sample", help="Exportar muestra para etiquetado")
    p_sample.add_argument("--n", type=int, default=48, help="Artículos por fuente (default: %(default)s)")
    p_sample.add_argument("--output", default="dataset_labels.csv", help="Archivo CSV de salida")
    p_sample.add_argument("--seed", type=int, default=42, help="Seed para reproducibilidad")
    p_sample.add_argument("--fuente", default=None, help="Limitar a una sola fuente")
    p_sample.set_defaults(func=cmd_sample)

    p_stats = sub.add_parser("stats", help="Mostrar estadísticas del repositorio")
    p_stats.set_defaults(func=cmd_stats)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
