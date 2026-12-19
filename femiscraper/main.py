import argparse
import json
import logging
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

os.environ.setdefault("LITELLM_LOG", "WARNING")

from sqlalchemy import func, select

from femiscraper.config import settings
from femiscraper.embeddings.embedder import Embedder
from femiscraper.embeddings.pipeline import EmbeddingPipeline
from femiscraper.ingest import IngestPipeline, advisory_lock, format_resumen
from femiscraper.scrapers.elsubmarino import ElSubmarinoScraper
from femiscraper.scrapers.eltribuno import ElTribunoScraper
from femiscraper.scrapers.jujuyaldia import JujuyAlDiaScraper
from femiscraper.scrapers.jujuyalmomento import JujuyAlMomentoScraper, parsear_rango_ids
from femiscraper.scrapers.jujuynoticias import JujuyNoticiasScraper
from femiscraper.scrapers.portaldelnorte import PortalDelNorteScraper
from femiscraper.scrapers.pregon import PregonScraper
from femiscraper.scrapers.quepasajujuy import QuePasaJujuyScraper
from femiscraper.scrapers.runner import ScraperRunner
from femiscraper.scrapers.somosjujuy import SomosJujuyScraper
from femiscraper.scrapers.todojujuy import TodoJujuyScraper
from femiscraper.storage.db import SessionLocal, engine
from femiscraper.storage.models import Noticia
from femiscraper.storage.repository import NoticiaRepository

logging.basicConfig(
    level=settings.LOG_LEVEL,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

_EMBEDDER_FACTORIES: dict[str, Callable[[], Embedder]] = {
    "intfloat/multilingual-e5-base": lambda: _make_local_embedder(
        "intfloat/multilingual-e5-base", dim=768, passage_prefix="passage: ", query_prefix="query: ", device="cpu"
    ),
    "sentence-transformers/paraphrase-multilingual-mpnet-base-v2": lambda: _make_local_embedder(
        "sentence-transformers/paraphrase-multilingual-mpnet-base-v2", dim=768, device="cpu"
    ),
    "hiiamsid/sentence_similarity_spanish_es": lambda: _make_local_embedder(
        "hiiamsid/sentence_similarity_spanish_es", dim=768, device="cpu"
    ),
    "voyage-3": lambda: _make_voyage_embedder("voyage-3"),
    "text-embedding-3-small": lambda: _make_openai_embedder("text-embedding-3-small", dim=1536),
}


def _make_local_embedder(model_id: str, dim: int, passage_prefix: str = "", query_prefix: str = "", device: str | None = None) -> Embedder:
    try:
        from femiscraper.embeddings.local import LocalEmbedder
    except ImportError:
        print(
            "ERROR: este comando requiere las dependencias ML. "
            "Instalá con: uv sync --extra ml (o usá la imagen Docker 'serve').",
            file=sys.stderr,
        )
        sys.exit(1)
    return LocalEmbedder(
        model_id,
        dim=dim,
        passage_prefix=passage_prefix,
        query_prefix=query_prefix,
        device=device,
        threads=settings.EMBEDDING_THREADS,
        ruta=settings.EMBEDDING_MODEL_PATH,
    )


def _make_voyage_embedder(model: str) -> Embedder:
    from femiscraper.embeddings.voyage import VoyageEmbedder
    return VoyageEmbedder(model)


def _make_openai_embedder(model: str, dim: int) -> Embedder:
    from femiscraper.embeddings.openai import OpenAIEmbedder
    return OpenAIEmbedder(model, dim=dim)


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


def _build_scrapers(
    fuentes: list[str],
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    extra: dict[str, dict] | None = None,
):
    """`extra`: kwargs adicionales por fuente (modos de recuperación)."""
    kwargs = dict(
        fecha_limite=settings.FECHA_LIMITE,
        delay_articulo=settings.DELAY_ARTICULO,
        delay_pagina=settings.DELAY_PAGINA,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
    )
    extra = extra or {}
    return [_SCRAPER_FACTORIES[f](**kwargs, **extra.get(f, {})) for f in fuentes]


def _modos_de_recuperacion(args: argparse.Namespace) -> dict[str, dict]:
    """Valida `--ids`/`--sitemap` y los traduce a kwargs del scraper."""
    def error(msg: str) -> None:
        print(f"ERROR: {msg}", file=sys.stderr)
        sys.exit(1)

    extra: dict[str, dict] = {}
    if args.ids is not None:
        if args.fuente != "jujuyalmomento":
            error("--ids solo vale con --fuente jujuyalmomento")
        try:
            extra["jujuyalmomento"] = {"ids": parsear_rango_ids(args.ids)}
        except ValueError as e:
            error(str(e))
    if args.sitemap:
        if args.fuente != "pregon":
            error("--sitemap solo vale con --fuente pregon")
        if args.desde is None:
            error("--sitemap requiere --desde")
        extra["pregon"] = {"sitemap": True}
    return extra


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

    extra = _modos_de_recuperacion(args)
    scrapers = _build_scrapers(fuentes, fecha_desde=args.desde, fecha_hasta=args.hasta, extra=extra)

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


def _resolve_embedder(modelo: str) -> Embedder:
    if modelo in _EMBEDDER_FACTORIES:
        return _EMBEDDER_FACTORIES[modelo]()
    if Path(modelo).is_dir():
        return _make_local_embedder(
            modelo,
            dim=settings.EMBEDDING_DIM,
            passage_prefix="passage: ",
            query_prefix="query: ",
            device="cpu",
        )
    modelos_str = ", ".join(sorted(_EMBEDDER_FACTORIES))
    raise ValueError(f"Modelo desconocido: '{modelo}'. Soportados: {modelos_str}")


def cmd_embed(args: argparse.Namespace) -> None:
    modelo = args.model or settings.EMBEDDING_MODEL
    if args.threads is not None:
        if args.threads < 1:
            print("ERROR: --threads debe ser >= 1", file=sys.stderr)
            sys.exit(1)
        settings.EMBEDDING_THREADS = args.threads
    if args.ruta_modelo:
        settings.EMBEDDING_MODEL_PATH = args.ruta_modelo

    if args.dry_run:
        with SessionLocal() as session:
            repo = NoticiaRepository(session)
            pendientes = list(
                repo.pendientes_de_embedding(
                    include_unclassified=args.include_unclassified, reindexar=args.reindexar
                )
            )
            etiqueta = "a reindexar" if args.reindexar else "pendientes de embedding"
            print(f"Noticias {etiqueta}: {len(pendientes)}")
        return

    try:
        embedder = _resolve_embedder(modelo)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)

    with SessionLocal() as session:
        repo = NoticiaRepository(session)
        pipeline = EmbeddingPipeline(embedder, repo, batch_size=args.batch_size)
        try:
            stats = pipeline.run(
                include_unclassified=args.include_unclassified, reindexar=args.reindexar
            )
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            sys.exit(1)
        session.commit()

    print(f"Modelo:     {stats.modelo}")
    print(f"Procesadas: {stats.procesadas}")
    print(f"Fragmentos: {stats.fragmentos}")
    print(f"Fallidas:   {stats.fallidas}")
    print(f"Skipped:    {stats.skipped}")
    print(f"Duración:   {stats.duracion_seg:.2f}s")


def _build_retriever(model: str | None, top_k: int, repo):
    from femiscraper.rag.retriever import Retriever

    modelo = model or settings.EMBEDDING_MODEL
    try:
        embedder = _resolve_embedder(modelo)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
    return Retriever(embedder, repo, top_k=top_k)


def cmd_search(args: argparse.Namespace) -> None:
    from femiscraper.rag.filters import RAGFilters

    if not args.query or not args.query.strip():
        print("ERROR: query no puede estar vacío", file=sys.stderr)
        sys.exit(1)

    if not (1 <= args.top_k <= 100):
        print(f"ERROR: --top-k debe estar en [1, 100], recibido: {args.top_k}", file=sys.stderr)
        sys.exit(1)

    fecha_desde = None
    fecha_hasta = None
    if args.fecha_desde:
        try:
            fecha_desde = date.fromisoformat(args.fecha_desde)
        except ValueError:
            print(f"ERROR: --fecha-desde formato inválido: {args.fecha_desde}", file=sys.stderr)
            sys.exit(1)
    if args.fecha_hasta:
        try:
            fecha_hasta = date.fromisoformat(args.fecha_hasta)
        except ValueError:
            print(f"ERROR: --fecha-hasta formato inválido: {args.fecha_hasta}", file=sys.stderr)
            sys.exit(1)

    filtros = RAGFilters(
        clasificacion=args.clasificacion or None,
        fuente=args.fuente or None,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
    )

    with SessionLocal() as session:
        repo = NoticiaRepository(session)
        retriever = _build_retriever(args.model, args.top_k, repo)
        result = retriever.retrieve(args.query, filtros=filtros)

    if args.output == "json":
        output = {
            "query": result.query,
            "embedder_model": result.embedder_model,
            "duracion_ms": result.duracion_ms,
            "docs": [
                {
                    "rank": d.rank,
                    "id": d.noticia.id,
                    "titulo": d.noticia.titulo,
                    "fuente": d.noticia.fuente,
                    "fecha": str(d.noticia.fecha),
                    "url": d.noticia.url,
                    "distancia": d.distancia,
                    "contenido": d.noticia.contenido,
                }
                for d in result.docs
            ],
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        if not result.docs:
            print("Sin resultados.")
            return
        for d in result.docs:
            print(f"[{d.rank}] {d.noticia.titulo} ({d.noticia.fuente}) dist={d.distancia:.4f}")
            print(f"    {d.noticia.url}")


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


def cmd_mcp_serve(args: argparse.Namespace) -> None:
    modelo = args.model or settings.EMBEDDING_MODEL
    if modelo not in _EMBEDDER_FACTORIES and not Path(modelo).is_dir():
        modelos_str = ", ".join(sorted(_EMBEDDER_FACTORIES))
        print(f"Modelo desconocido: '{modelo}'. Soportados: {modelos_str}", file=sys.stderr)
        sys.exit(1)

    os.environ["EMBEDDING_MODEL"] = modelo

    import uvicorn

    from femiscraper.mcp_server.server import app

    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        lifespan="on",
    )


def cmd_mcp_consultas(args: argparse.Namespace) -> None:
    """Resumen de las llamadas al MCP por día, origen y tool."""
    from femiscraper.storage.repository import ConsultaMcpRepository

    desde = datetime.now(timezone.utc) - timedelta(days=args.dias)
    with SessionLocal() as session:
        filas = ConsultaMcpRepository(session).resumen(desde)

    if not filas:
        print(f"Sin consultas al MCP en los últimos {args.dias} días.")
        return

    print(f"\n{'Día':<12} {'Origen':<8} {'Tool':<20} {'Llamadas':>8} {'Clientes':>8} {'Errores':>8} {'Límite':>7}")
    print("-" * 77)
    for f in filas:
        print(
            f"{str(f.dia):<12} {f.origen:<8} {f.tool:<20} {f.llamadas:>8} "
            f"{f.clientes:>8} {f.errores:>8} {f.rechazos_limite:>7}"
        )


def cmd_mcp_purgar_consultas(args: argparse.Namespace) -> None:
    """Borra las consultas al MCP más viejas que MCP_RETENCION_DIAS."""
    from femiscraper.storage.repository import ConsultaMcpRepository

    antes_de = datetime.now(timezone.utc) - timedelta(days=settings.MCP_RETENCION_DIAS)
    with SessionLocal() as session:
        borradas = ConsultaMcpRepository(session).purgar(antes_de)
        session.commit()
    print(f"Consultas MCP purgadas: {borradas} (anteriores a {settings.MCP_RETENCION_DIAS} días)")


def cmd_train(args: argparse.Namespace) -> None:
    from femiscraper.classifier.trainer import ClassifierTrainer

    csv_path = Path(args.csv)
    if not csv_path.exists():
        print(f"ERROR: dataset no encontrado: {csv_path}", file=sys.stderr)
        sys.exit(1)

    trainer = ClassifierTrainer(csv_path, label_col=getattr(args, "label_col", "etiqueta"))
    metrics = trainer.train(args.output)

    print("=== Cross-Validation Results ===")
    print(f"F1 macro:          {metrics['f1_macro']:.4f}")
    print(f"Precision macro:   {metrics['precision_macro']:.4f}")
    print(f"Recall macro:      {metrics['recall_macro']:.4f}")
    if "f1_relevante" in metrics:
        print(f"F1 relevante:      {metrics['f1_relevante']:.4f}")
    print()
    for i, (f1, p, r) in enumerate(zip(
        metrics["f1_macro_per_fold"],
        metrics["precision_macro_per_fold"],
        metrics["recall_macro_per_fold"],
    )):
        print(f"  Fold {i+1}: F1={f1:.4f}  P={p:.4f}  R={r:.4f}")

    # En esquema binario el criterio del TF es F1(relevante) >= 0.80; si no,
    # se usa F1 macro como referencia general.
    metrica_clave = metrics.get("f1_relevante", metrics["f1_macro"])
    nombre = "F1 relevante" if "f1_relevante" in metrics else "F1 macro"
    if metrica_clave < 0.80:
        print(f"\n[WARN] {nombre} {metrica_clave:.3f} < 0.80 — criterio del TF no alcanzado")

    print(f"\nModelo guardado en: {args.output}")


def cmd_classify(args: argparse.Namespace) -> None:
    from femiscraper.classifier.batch import classify_pending

    model_path = Path(args.model)

    with SessionLocal() as session:
        repo = NoticiaRepository(session)

        if args.dry_run:
            noticias = list(repo.sin_clasificar())
            print(f"Noticias sin clasificar: {len(noticias)}")
            return

        try:
            total_por_clase = classify_pending(session, model_path, args.batch_size)
        except FileNotFoundError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            sys.exit(1)

        total = sum(total_por_clase.values())
        print(f"Clasificación completada: {total} noticias")
        for clase, count in sorted(total_por_clase.items(), key=lambda x: -x[1]):
            print(f"  {clase}: {count}")


def cmd_extraer(args: argparse.Namespace) -> None:
    """Extrae `tipo_caso` + campos UFEM vía LLM sobre las relevantes."""
    from femiscraper.llm.batch import (
        extraer_pendientes,
        format_resumen_extraccion,
    )
    from femiscraper.llm.extractor import ExtractorError

    with SessionLocal() as session:
        repo = NoticiaRepository(session)

        if args.reset_llm:
            pendientes = len(list(
                session.scalars(
                    select(Noticia).where(
                        Noticia.llm_model.is_not(None), Noticia.tipo_caso_origen == "llm"
                    )
                )
            ))
            if args.dry_run:
                print(f"Filas a resetear (extraidas por el LLM): {pendientes}")
                print("Las correcciones manuales (tipo_caso_origen = 'manual') no se tocan.")
                return
            n = repo.resetear_extraccion_llm()
            session.commit()
            print(f"Reset de la capa 2: {n} filas devueltas a la cola.")
            return

        candidatas = list(
            repo.cola_relevantes(
                solo_pendientes=not args.todas, limit=args.limit
            )
        )
        if args.dry_run:
            print(f"Noticias a extraer: {len(candidatas)}")
            return

        try:
            resumen = extraer_pendientes(
                session,
                limit=args.limit,
                umbral=args.umbral,
                force=args.force,
                model=args.model,
                solo_pendientes=not args.todas,
            )
        except ExtractorError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            sys.exit(1)

        print(format_resumen_extraccion(resumen))


def _bool_o_none(valor: str | None) -> bool | None:
    if valor is None:
        return None
    return {"true": True, "false": False}[valor]


def _linea_nota(n) -> str:
    fuera = {True: "fuera", False: "jujuy", None: "-"}[n.fuera_de_jujuy]
    return (
        f"{n.id:>6}  {n.fecha}  {n.fuente:<14} {n.clasificacion:<11} "
        f"{(n.tipo_caso or '-'):<10} {fuera:<5}  {(n.titulo or '')[:80]}"
    )


def cmd_revisar_capa2(args: argparse.Namespace) -> None:
    """Revisión humana de la capa 2: colas, muestra, correcciones e indicadores."""
    from femiscraper.revision import exportar_correcciones, format_indicadores, indicadores

    with SessionLocal() as session:
        repo = NoticiaRepository(session)
        if args.accion_rev == "cola":
            notas = repo.cola_dudas(args.limit) if args.cual == "dudas" else repo.cola_rechazos(args.limit)
            for n in notas:
                extra = f"  capa1={n.score_clasificacion:.2f}" if args.cual == "rechazos" and n.score_clasificacion is not None else ""
                print(_linea_nota(n) + extra)
            print(f"\n{len(notas)} notas en la cola de {args.cual}")
        elif args.accion_rev == "muestra":
            notas = repo.muestra_rechazos(args.semilla, args.n)
            for n in notas:
                print(_linea_nota(n))
            print(f"\nMuestra aleatoria de {len(notas)} rechazos (semilla {args.semilla}).")
            print(f"Registrar cada revisión con --origen muestra_aleatoria --semilla {args.semilla}")
        elif args.accion_rev in ("corregir", "confirmar"):
            antes = session.get(Noticia, args.id)
            antes_txt = _linea_nota(antes) if antes is not None else None
            try:
                repo.registrar_revision(
                    args.id,
                    accion=args.accion_rev,
                    origen=args.origen,
                    revisado_por=args.por,
                    tipo_caso=getattr(args, "tipo", None),
                    fuera_de_jujuy=_bool_o_none(getattr(args, "fuera_de_jujuy", None)),
                    semilla=args.semilla,
                    nota=args.nota,
                )
            except ValueError as exc:
                session.rollback()
                print(f"ERROR: {exc}", file=sys.stderr)
                sys.exit(1)
            session.commit()
            print(f"antes:   {antes_txt}")
            print(f"después: {_linea_nota(session.get(Noticia, args.id))}")
        elif args.accion_rev == "indicadores":
            dudas, relevantes = repo.conteo_dudas()
            print(format_indicadores(indicadores(repo.revisiones(), dudas=dudas, relevantes=relevantes)))
        elif args.accion_rev == "exportar":
            try:
                n = exportar_correcciones(repo.correcciones_para_exportar(), args.salida)
            except ValueError as exc:
                print(f"ERROR: {exc}", file=sys.stderr)
                sys.exit(1)
            print(f"{n} correcciones exportadas a {args.salida}")


def cmd_jurisdiccion(args: argparse.Namespace) -> None:
    """Completa `fuera_de_jujuy` en las notas ya tipificadas (reproceso)."""
    from femiscraper.llm.batch import (
        format_resumen_jurisdiccion,
        marcar_jurisdiccion_pendientes,
    )
    from femiscraper.llm.extractor import ExtractorError

    with SessionLocal() as session:
        if args.dry_run:
            pendientes = NoticiaRepository(session).cola_jurisdiccion(limit=args.limit)
            print(f"Noticias sin jurisdicción: {len(pendientes)}")
            return
        try:
            resumen = marcar_jurisdiccion_pendientes(
                session, limit=args.limit, hilos=args.hilos, model=args.model
            )
        except (ExtractorError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            sys.exit(1)
        print(format_resumen_jurisdiccion(resumen))


def _ingest_stage_scrape() -> dict:
    from femiscraper.vigilancia import VENTANA_DIAS, avisos_fuentes

    scrapers = _build_scrapers(list(_SCRAPER_FACTORIES))
    runner = ScraperRunner(scrapers, SessionLocal)
    stats_list = runner.run()
    hoy = date.today()
    with SessionLocal() as session:
        dias = NoticiaRepository(session).dias_con_notas_por_fuente(
            desde=hoy - timedelta(days=VENTANA_DIAS)
        )
    avisos = avisos_fuentes(
        [s.fuente for s in scrapers],
        dias,
        {s.fuente: s.error for s in stats_list if s.error},
        hoy=hoy,
        minimo=settings.ALERTA_FUENTE_DIAS,
    )
    return {
        "guardadas": sum(s.guardadas for s in stats_list),
        "duplicadas": sum(s.duplicadas for s in stats_list),
        "invalidas": sum(s.invalidas for s in stats_list),
        "avisos": avisos,
    }


def _ingest_stage_classify(model_path: Path, batch_size: int) -> dict[str, int]:
    from femiscraper.classifier.batch import classify_pending

    with SessionLocal() as session:
        return classify_pending(session, model_path, batch_size)


def _ingest_stage_embed(modelo: str) -> dict[str, int]:
    embedder = _resolve_embedder(modelo)
    with SessionLocal() as session:
        repo = NoticiaRepository(session)
        pipeline = EmbeddingPipeline(embedder, repo)
        stats = pipeline.run()
        session.commit()
    return {"embebidas": stats.procesadas, "fallidas": stats.fallidas}


def _ingest_stage_extraer() -> dict[str, int]:
    """Capa 2 LLM sobre relevantes sin tipo_caso (enriquece, no compuerta).

    Degrada graceful si no hay OPENCODE_GO_API_KEY configurada: la ingesta no
    debe fallar por falta de extracción (el RAG funciona sin tipo_caso).
    """
    from femiscraper.llm.batch import extraer_pendientes
    from femiscraper.llm.extractor import ExtractorError

    if settings.OPENCODE_GO_API_KEY is None:
        return {"skipped_sin_key": 1}

    try:
        with SessionLocal() as session:
            resumen = extraer_pendientes(session, solo_pendientes=True)
        # Si habia cola y no se proceso ni una, el problema es sistemico
        # (proveedor, credencial, contrato de la API), no de los datos: tiene que
        # verse como FALLO en el resumen del ingest y no como `ok`.
        if resumen["total"] == 0 and resumen["errores"] > 0:
            raise RuntimeError(
                f"Capa 2 caida: erraron las {resumen['errores']} noticias de la cola "
                "y no se proceso ninguna. Revisa el proveedor LLM y la credencial."
            )
        return {
            "total": resumen["total"],
            "no_aplica": resumen["no_aplica"],
            "abstenciones": resumen["abstenciones"],
            "errores_llm": resumen["errores"],
            "con_ufem": resumen["con_ufem"],
        }
    except ExtractorError as exc:
        logging.warning("Capa 2 (extraer) degradada: %s", exc)
        return {"skipped_error": str(exc)[:80]}


def cmd_ingest(args: argparse.Namespace) -> None:
    modelo = args.model or settings.EMBEDDING_MODEL
    classifier_model = Path(args.classifier_model)

    stages = [
        ("scrape", _ingest_stage_scrape),
        ("classify", lambda: _ingest_stage_classify(classifier_model, args.batch_size)),
        ("embed", lambda: _ingest_stage_embed(modelo)),
        ("extraer", _ingest_stage_extraer),
    ]

    pipeline = IngestPipeline(
        stages,
        retries=args.retries,
        backoff_base=args.backoff_base,
        lock_factory=lambda: advisory_lock(engine),
    )
    stats = pipeline.run()

    print(format_resumen(stats))
    sys.exit(0 if stats.ok else 1)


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
    p_scrape.add_argument("--desde", type=date.fromisoformat, default=None, help="Fecha mínima YYYY-MM-DD (backfill histórico; overridea FECHA_LIMITE en esta corrida)")
    p_scrape.add_argument("--hasta", type=date.fromisoformat, default=None, help="Fecha máxima YYYY-MM-DD (limita la ventana por arriba)")
    p_scrape.add_argument("--ids", default=None, metavar="DESDE-HASTA", help="Recuperación: recorrer ids de nota correlativos (solo jujuyalmomento), p. ej. 210262-211274")
    p_scrape.add_argument("--sitemap", action="store_true", help="Recuperación: descubrir notas por el sitemap (solo pregon; requiere --desde)")
    p_scrape.set_defaults(func=cmd_scrape)

    p_sample = sub.add_parser("sample", help="Exportar muestra para etiquetado")
    p_sample.add_argument("--n", type=int, default=48, help="Artículos por fuente (default: %(default)s)")
    p_sample.add_argument("--output", default="dataset_labels.csv", help="Archivo CSV de salida")
    p_sample.add_argument("--seed", type=int, default=42, help="Seed para reproducibilidad")
    p_sample.add_argument("--fuente", default=None, help="Limitar a una sola fuente")
    p_sample.set_defaults(func=cmd_sample)

    p_stats = sub.add_parser("stats", help="Mostrar estadísticas del repositorio")
    p_stats.set_defaults(func=cmd_stats)

    p_embed = sub.add_parser("embed", help="Generar embeddings para noticias pendientes")
    p_embed.add_argument("--model", default=None, help="Modelo embedder a usar (override de settings)")
    p_embed.add_argument("--batch-size", type=int, default=32, dest="batch_size", help="Tamaño de batch (default: %(default)s)")
    p_embed.add_argument("--include-unclassified", action="store_true", dest="include_unclassified", help="Incluir noticias sin_clasificar")
    p_embed.add_argument("--dry-run", action="store_true", dest="dry_run", help="Solo contar pendientes, no generar embeddings")
    p_embed.add_argument("--reindexar", action="store_true", help="Regenerar los fragmentos de todas las notas del alcance, estén o no indexadas")
    p_embed.add_argument("--threads", type=int, default=None, help="Hilos de CPU del modelo local (default: EMBEDDING_THREADS)")
    p_embed.add_argument("--ruta-modelo", default=None, dest="ruta_modelo", help="Directorio local con los pesos del modelo (no cambia el nombre registrado)")
    p_embed.set_defaults(func=cmd_embed)

    p_search = sub.add_parser("search", help="Buscar noticias por similitud semántica")
    p_search.add_argument("query", help="Texto de búsqueda en lenguaje natural")
    p_search.add_argument("--top-k", type=int, default=5, dest="top_k", help="Máximo de resultados (default: %(default)s)")
    p_search.add_argument("--fuente", action="append", default=[], help="Filtrar por fuente (repetible)")
    p_search.add_argument("--clasificacion", action="append", default=[], help="Filtrar por clasificación (repetible)")
    p_search.add_argument("--fecha-desde", default=None, dest="fecha_desde", help="Fecha mínima YYYY-MM-DD")
    p_search.add_argument("--fecha-hasta", default=None, dest="fecha_hasta", help="Fecha máxima YYYY-MM-DD")
    p_search.add_argument("--model", default=None, help="Override del modelo embedder")
    p_search.add_argument("--output", choices=["json", "text"], default="json", help="Formato de salida (default: json)")
    p_search.set_defaults(func=cmd_search)

    p_mcp = sub.add_parser("mcp-serve", help="Arrancar servidor MCP HTTP")
    p_mcp.add_argument("--host", default=settings.MCP_HOST, help="Host de bind (default: %(default)s)")
    p_mcp.add_argument("--port", type=int, default=settings.MCP_PORT, help="Puerto de bind (default: %(default)s)")
    p_mcp.add_argument("--model", default=settings.EMBEDDING_MODEL, help="Modelo embedder a usar (default: %(default)s)")
    p_mcp.set_defaults(func=cmd_mcp_serve)

    p_mcpc = sub.add_parser("mcp-consultas", help="Resumen de las consultas al MCP (por día, origen y tool)")
    p_mcpc.add_argument("--dias", type=int, default=7, help="Días hacia atrás (default: %(default)s)")
    p_mcpc.set_defaults(func=cmd_mcp_consultas)

    p_mcpp = sub.add_parser("mcp-purgar-consultas", help="Borrar consultas al MCP más viejas que MCP_RETENCION_DIAS")
    p_mcpp.set_defaults(func=cmd_mcp_purgar_consultas)

    p_train = sub.add_parser("train", help="Entrenar clasificador TF-IDF + LR")
    p_train.add_argument("--csv", default="dataset_labels.csv", help="Dataset CSV de entrada (default: %(default)s)")
    p_train.add_argument("--label-col", default="etiqueta", dest="label_col", help="Columna de etiqueta a usar (default: %(default)s; para binario: 'Clasificador Binario')")
    p_train.add_argument("--output", default="models/classifier.joblib", help="Modelo de salida (default: %(default)s)")
    p_train.add_argument("--cv", type=int, default=5, help="Folds de cross-validation (default: %(default)s)")
    p_train.set_defaults(func=cmd_train)

    p_classify = sub.add_parser("classify", help="Clasificar noticias sin_clasificar")
    p_classify.add_argument("--model", default="models/classifier.joblib", help="Modelo entrenado (default: %(default)s)")
    p_classify.add_argument("--batch-size", type=int, default=256, dest="batch_size", help="Tamaño de batch (default: %(default)s)")
    p_classify.add_argument("--dry-run", action="store_true", dest="dry_run", help="Solo contar pendientes, no clasificar")
    p_classify.set_defaults(func=cmd_classify)

    p_extraer = sub.add_parser("extraer", help="Extraer tipo_caso + campos UFEM vía LLM (capa 2)")
    p_extraer.add_argument("--model", default=None, help=f"Modelo LLM (default: settings.LLM_MODEL = {settings.LLM_MODEL})")
    p_extraer.add_argument("--umbral", type=float, default=None, dest="umbral", help="Umbral de confianza para abstención (default: settings.LLM_UMBRAL_CONFIANZA)")
    p_extraer.add_argument("--limit", type=int, default=None, help="Máximo de noticias a procesar")
    p_extraer.add_argument("--dry-run", action="store_true", dest="dry_run", help="Solo contar la cola, no extraer")
    p_extraer.add_argument("--force", action="store_true", help="Sobrescribir noticias ya sub-clasificadas (manuales incluidas)")
    p_extraer.add_argument("--todas", action="store_true", help="Incluir todas las relevantes (default: solo sin tipo_caso)")
    p_extraer.add_argument("--reset-llm", action="store_true", dest="reset_llm", help="Devolver a la cola lo extraido por el LLM (no toca las manuales) y salir")
    p_extraer.set_defaults(func=cmd_extraer)

    p_jur = sub.add_parser(
        "jurisdiccion",
        help="Completar fuera_de_jujuy en las notas ya tipificadas (no toca tipo_caso ni UFEM)",
    )
    p_jur.add_argument("--model", default=None, help="Modelo LLM (default: settings.LLM_MODEL)")
    p_jur.add_argument("--limit", type=int, default=None, help="Máximo de noticias a procesar")
    p_jur.add_argument("--hilos", type=int, default=4, help="Llamadas al LLM en paralelo (default: 4)")
    p_jur.add_argument("--dry-run", action="store_true", dest="dry_run", help="Solo contar las pendientes")
    p_jur.set_defaults(func=cmd_jurisdiccion)

    p_rev = sub.add_parser(
        "revisar-capa2",
        help="Revisión humana de la capa 2: dudas, rechazos, correcciones e indicadores",
    )
    rev = p_rev.add_subparsers(dest="accion_rev", required=True)
    r_cola = rev.add_parser("cola", help="Listar la cola de dudas o de rechazos sin revisar")
    r_cola.add_argument("cual", choices=["dudas", "rechazos"])
    r_cola.add_argument("--limit", type=int, default=50, help="Máximo a listar (default: %(default)s)")
    r_muestra = rev.add_parser("muestra", help="Muestra aleatoria reproducible de rechazos sin revisar")
    r_muestra.add_argument("cual", choices=["rechazos"])
    r_muestra.add_argument("--semilla", type=int, required=True)
    r_muestra.add_argument("--n", type=int, required=True)
    for nombre, ayuda in (
        ("corregir", "Fijar el tipo_caso de una duda o clasificación, devolver un rechazo o rechazar a mano"),
        ("confirmar", "Confirmar que un rechazo (no_aplica) era correcto"),
    ):
        r = rev.add_parser(nombre, help=ayuda)
        r.add_argument("--id", type=int, required=True)
        if nombre == "corregir":
            r.add_argument("--tipo", required=True, choices=["femicidio", "tentativa", "contexto", "no_aplica"])
            r.add_argument("--fuera-de-jujuy", choices=["true", "false"], default=None, dest="fuera_de_jujuy")
        r.add_argument("--origen", required=True, choices=["muestra_aleatoria", "cola_priorizada", "puntual"],
                       help="De dónde salió la revisión (la tasa de rechazos erróneos usa solo muestra_aleatoria)")
        r.add_argument("--semilla", type=int, default=None, help="Obligatoria con --origen muestra_aleatoria")
        r.add_argument("--por", required=True, help="Quién revisa (no se publica)")
        r.add_argument("--nota", default=None, help="Motivo o comentario")
    rev.add_parser("indicadores", help="Dudas, tasa de rechazos erróneos por origen y matriz anterior → nuevo")
    r_exp = rev.add_parser("exportar", help="Exportar las correcciones en el formato del set dorado (archivo aparte)")
    r_exp.add_argument("--salida", required=True, help="CSV de salida (nunca dataset_tipo_caso.csv, que está congelado)")
    p_rev.set_defaults(func=cmd_revisar_capa2)

    p_ingest = sub.add_parser("ingest", help="Orquestar pipeline scrape -> classify -> embed")
    p_ingest.add_argument("--retries", type=int, default=1, help="Reintentos por stage (default: %(default)s)")
    p_ingest.add_argument("--backoff-base", type=float, default=30.0, dest="backoff_base", help="Base del backoff exponencial en segundos (default: %(default)s)")
    p_ingest.add_argument("--model", default=None, help="Modelo embedder a usar (override de settings)")
    p_ingest.add_argument("--batch-size", type=int, default=256, dest="batch_size", help="Tamaño de batch del stage classify (default: %(default)s)")
    p_ingest.add_argument("--classifier-model", default="models/classifier.joblib", dest="classifier_model", help="Modelo del clasificador (default: %(default)s)")
    p_ingest.set_defaults(func=cmd_ingest)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
