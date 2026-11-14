"""Evalúa el retrieval: compara modelos de embeddings abiertos contra BM25.

Usa el eval set validado por la co-directora (`data/rag_eval_set.yaml`) sobre el
corpus congelado: noticias `relevante` con `fecha_scraping` anterior al corte, que
es la colección sobre la que se anotaron los `relevant_ids`. Sin el corte, las
relevantes posteriores sin anotar contarían como falsos positivos.

Cada modelo embebe el corpus completo con sus propios vectores (los de la base son
solo del modelo de producción) y responde las queries por similitud coseno. Además se
evalúa una búsqueda híbrida (fusión RRF de e5 y BM25) y se compara cada par de sistemas
con un bootstrap pareado sobre las queries. Reporta MRR, P@k, R@k y nDCG@k en total, por
tipo de query y por query. Las queries vacías a propósito (q09, q14, q15) se informan
aparte y no entran en las medias.

Además evalúa el indexado de la nota completa (cambio `indexar-notas-fragmentadas`):
el título antepuesto, la nota partida en fragmentos y la limpieza del relleno, con el
mismo código que usa producción (`femiscraper.embeddings.fragmentos`). Con `--indice-bd`
suma el índice realmente desplegado, consultado a través del repositorio.

Ver `docs/eval_retrieval.md` para la definición de cada métrica y las referencias.

Uso (necesita el extra `ml`, p.ej. dentro de la imagen serve):
    python scripts/evaluar_retrieval.py --json salida.json [--md salida.md] [--k 5]

    # Solo e5 y sus variantes, con el modelo en disco y el índice desplegado:
    python scripts/evaluar_retrieval.py --json salida.json --modelos multilingual-e5-base \
        --ruta-modelo multilingual-e5-base=/tmp/multilingual-e5-base --indice-bd
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
from sqlalchemy import select  # noqa: E402

from femiscraper.config import settings  # noqa: E402
from femiscraper.embeddings.fragmentos import (  # noqa: E402
    fragmentar,
    texto_de_fragmento,
    texto_para_indexar,
)
from femiscraper.embeddings.local import LocalEmbedder  # noqa: E402
from femiscraper.rag.eval.bm25 import BM25Index  # noqa: E402
from femiscraper.rag.eval.eval_set import load_eval_set  # noqa: E402
from femiscraper.rag.eval.metrics import (  # noqa: E402
    mrr,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
)
from femiscraper.storage.db import SessionLocal  # noqa: E402
from femiscraper.storage.models import Noticia  # noqa: E402
from femiscraper.storage.repository import NoticiaRepository  # noqa: E402

# Los dos modelos comerciales del plan original (voyage-3, text-embedding-3-small)
# quedaron fuera: el proveedor del proyecto (OpenCode Go) no ofrece embeddings y no
# se justificaba sumar dos APIs pagas ni enviar el corpus a terceros (2026-10-12).
MODELOS = [
    {
        "nombre": "multilingual-e5-base",
        "model_id": "intfloat/multilingual-e5-base",
        "dim": 768,
        "passage_prefix": "passage: ",
        "query_prefix": "query: ",
    },
    {
        "nombre": "paraphrase-multilingual-mpnet",
        "model_id": "sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
        "dim": 768,
    },
    {
        "nombre": "spanish-similarity (BETO)",
        "model_id": "hiiamsid/sentence_similarity_spanish_es",
        "dim": 768,
    },
]


E5 = "multilingual-e5-base"
E5_TITULO = "e5 truncado + título"
E5_FRAG = "e5 fragmentado + título"
E5_FRAG_LIMPIO = "e5 fragmentado + título + limpieza"
INDICE_BD = "Índice desplegado (base de datos)"


def cargar_corpus(corte: date) -> tuple[list[int], list[str], list]:
    with SessionLocal() as session:
        filas = session.execute(
            select(Noticia.id, Noticia.contenido, Noticia.titulo, Noticia.fuente)
            .where(Noticia.clasificacion == "relevante", Noticia.fecha_scraping < corte)
            .order_by(Noticia.id)
        ).all()
    # `textos` es lo que embebía el pipeline original: solo el contenido.
    return [f.id for f in filas], [f.contenido or "" for f in filas], filas


def crear_embedder(cfg: dict, rutas: dict[str, str]) -> LocalEmbedder:
    return LocalEmbedder(
        rutas.get(cfg["nombre"], cfg["model_id"]),
        dim=cfg["dim"],
        passage_prefix=cfg.get("passage_prefix", ""),
        query_prefix=cfg.get("query_prefix", ""),
        device="cpu",
    )


def _normalizar(m: np.ndarray) -> np.ndarray:
    return m / (np.linalg.norm(m, axis=-1, keepdims=True) + 1e-9)


def rankear_embeddings(embedder: LocalEmbedder, ids: list[int], textos: list[str], queries: list[str], k: int) -> tuple[list[list[int]], float]:
    inicio = time.monotonic()
    corpus = _normalizar(np.asarray(embedder.embed_documents(textos), dtype=np.float32))
    rankings = []
    for q in queries:
        v = _normalizar(np.asarray(embedder.embed_query(q), dtype=np.float32))
        orden = np.argsort(-(corpus @ v))[:k]
        rankings.append([ids[i] for i in orden])
    return rankings, time.monotonic() - inicio


def rankear_fragmentos(
    embedder: LocalEmbedder, ids: list[int], notas: list, queries: list[str], k: int, limpiar: bool
) -> tuple[list[list[int]], float, dict]:
    """Nota completa en fragmentos con el título; puntaje de la nota = mejor fragmento.

    Usa las mismas funciones que `EmbeddingPipeline`, así lo medido es lo desplegado.
    """
    inicio = time.monotonic()
    tok = embedder.tokenizador
    textos: list[str] = []
    dueño: list[int] = []
    for pos, nota in enumerate(notas):
        cuerpo = texto_para_indexar(nota) if limpiar else (nota.contenido or "").strip()
        for frag in fragmentar(cuerpo, tok):
            textos.append(texto_de_fragmento(nota.titulo, frag, tok))
            dueño.append(pos)
    vectores = _normalizar(np.asarray(embedder.embed_documents(textos), dtype=np.float32))
    dueño_np = np.asarray(dueño)
    rankings = []
    for q in queries:
        v = _normalizar(np.asarray(embedder.embed_query(q), dtype=np.float32))
        puntaje = np.full(len(ids), -np.inf, dtype=np.float32)
        np.maximum.at(puntaje, dueño_np, vectores @ v)
        orden = np.argsort(-puntaje)[:k]
        rankings.append([ids[i] for i in orden])
    info = {"fragmentos": len(textos), "por_nota": round(len(textos) / max(len(ids), 1), 2)}
    return rankings, time.monotonic() - inicio, info


def rankear_indice_bd(embedder: LocalEmbedder, ids: list[int], queries: list[str], k: int) -> tuple[list[list[int]], float]:
    """El índice desplegado, por el mismo camino que el MCP (`buscar_por_similitud`).

    La base tiene notas posteriores al corte: se pide el ranking completo y se
    descartan las que no están en el corpus congelado.
    """
    inicio = time.monotonic()
    congelado = set(ids)
    rankings = []
    with SessionLocal() as session:
        repo = NoticiaRepository(session)
        total = session.query(Noticia.id).count()
        for q in queries:
            filas = repo.buscar_por_similitud(embedder.embed_query(q), top_k=total)
            rankings.append([n.id for n, _ in filas if n.id in congelado][:k])
            session.rollback()
    return rankings, time.monotonic() - inicio


def promedio(valores: list[float]) -> float:
    validos = [v for v in valores if not math.isnan(v)]
    return round(sum(validos) / len(validos), 4) if validos else float("nan")


def metricas(rankings: list[list[int]], anotaciones, k: int) -> dict:
    pares = [(r, a.relevant_ids) for r, a in zip(rankings, anotaciones) if a.relevant_ids]
    return {
        "MRR": promedio([mrr(r, rel) for r, rel in pares]),
        f"P@{k}": promedio([precision_at_k(r, rel, k) for r, rel in pares]),
        f"R@{k}": promedio([recall_at_k(r, rel, k) for r, rel in pares]),
        f"nDCG@{k}": promedio([ndcg_at_k(r, rel, k) for r, rel in pares]),
    }


# Constante de RRF (Cormack, Clarke y Büttcher, 2009): amortigua el peso de las primeras
# posiciones para que un documento bien ubicado en ambas listas supere a uno que solo
# encabeza una.
RRF_K = 60
SISTEMA_HIBRIDO = "Híbrido e5 + BM25 (RRF)"


def fusion_rrf(*rankings: list[int], k: int = RRF_K) -> list[int]:
    puntaje: dict[int, float] = {}
    for ranking in rankings:
        for posicion, doc in enumerate(ranking, start=1):
            puntaje[doc] = puntaje.get(doc, 0.0) + 1.0 / (k + posicion)
    return [doc for doc, _ in sorted(puntaje.items(), key=lambda x: -x[1])]


def bootstrap_pareado(x: list[float], y: list[float], n: int = 10_000, semilla: int = 20261012) -> dict:
    """Diferencia media x − y por query, con IC 95 % y p bilateral por bootstrap percentil.

    Se remuestrean queries con reposición (Efron y Tibshirani, 1993; Sakai, 2006): la unidad
    de muestreo es la query, no el documento.
    """
    rnd = random.Random(semilla)
    dif = [a - b for a, b in zip(x, y)]
    medias = sorted(sum(dif[rnd.randrange(len(dif))] for _ in dif) / len(dif) for _ in range(n))
    p = 2 * min(sum(m <= 0 for m in medias), sum(m >= 0 for m in medias)) / n
    return {
        "diferencia": round(sum(dif) / len(dif), 4),
        "ic95": [round(medias[int(0.025 * n)], 4), round(medias[int(0.975 * n)], 4)],
        "p": round(min(p, 1.0), 4),
        "gana": sum(d > 0 for d in dif),
        "pierde": sum(d < 0 for d in dif),
        "empata": sum(d == 0 for d in dif),
    }


def tabla_md(filas: dict[str, dict], columnas: list[str]) -> str:
    lineas = ["| Sistema | " + " | ".join(columnas) + " |", "|---|" + "---:|" * len(columnas)]
    for nombre, m in filas.items():
        lineas.append(f"| {nombre} | " + " | ".join(f"{m[c]:.3f}" for c in columnas) + " |")
    return "\n".join(lineas)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--eval-set", default="data/rag_eval_set.yaml")
    parser.add_argument("--corte", default="2026-07-11", help="fecha_scraping < corte")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--json", required=True)
    parser.add_argument("--md")
    parser.add_argument(
        "--modelos", help="subconjunto de modelos, separados por coma (default: todos)"
    )
    parser.add_argument(
        "--ruta-modelo",
        action="append",
        default=[],
        metavar="NOMBRE=RUTA",
        help="carga el modelo NOMBRE desde un directorio local en lugar de Hugging Face",
    )
    parser.add_argument(
        "--indice-bd",
        action="store_true",
        help="evalúa también el índice desplegado en la base (según FRAGMENTOS_ACTIVOS)",
    )
    args = parser.parse_args()
    rutas = dict(r.split("=", 1) for r in args.ruta_modelo)
    elegidos = set(args.modelos.split(",")) if args.modelos else {c["nombre"] for c in MODELOS}
    modelos = [c for c in MODELOS if c["nombre"] in elegidos]
    if not modelos:
        parser.error(f"--modelos no coincide con ninguno de: {[c['nombre'] for c in MODELOS]}")

    anotaciones = load_eval_set(Path(args.eval_set))
    queries = [a.query for a in anotaciones]
    ids, textos, notas = cargar_corpus(date.fromisoformat(args.corte))
    print(f"Corpus congelado: {len(ids)} noticias relevantes (fecha_scraping < {args.corte})")

    faltan = sorted({i for a in anotaciones for i in a.relevant_ids} - set(ids))
    if faltan:
        print(f"⚠️  relevant_ids fuera del corpus congelado (no se pueden recuperar): {faltan}")

    # Rankings profundos para que la fusión RRF tenga material; las métricas usan k.
    profundidad = max(args.k, 50)
    sistemas: dict[str, list[list[int]]] = {}
    duraciones: dict[str, float] = {}
    indexado: dict[str, dict] = {}
    for cfg in modelos:
        embedder = crear_embedder(cfg, rutas)
        sistemas[cfg["nombre"]], duraciones[cfg["nombre"]] = rankear_embeddings(
            embedder, ids, textos, queries, profundidad
        )
        print(f"  {cfg['nombre']}: {duraciones[cfg['nombre']]:.0f} s")
        if cfg["nombre"] != E5:
            continue
        # Variantes de indexado sobre el modelo de producción.
        con_titulo = [f"{n.titulo}. {n.contenido or ''}" for n in notas]
        sistemas[E5_TITULO], duraciones[E5_TITULO] = rankear_embeddings(
            embedder, ids, con_titulo, queries, profundidad
        )
        for nombre, limpiar in ((E5_FRAG, False), (E5_FRAG_LIMPIO, True)):
            sistemas[nombre], duraciones[nombre], indexado[nombre] = rankear_fragmentos(
                embedder, ids, notas, queries, profundidad, limpiar
            )
            print(f"  {nombre}: {duraciones[nombre]:.0f} s, {indexado[nombre]}")
        if args.indice_bd:
            sistemas[INDICE_BD], duraciones[INDICE_BD] = rankear_indice_bd(
                embedder, ids, queries, profundidad
            )
            indexado[INDICE_BD] = {"fragmentos_activos": settings.FRAGMENTOS_ACTIVOS}
    bm25 = BM25Index(list(zip(ids, textos)))
    sistemas["BM25 (baseline)"] = [[d for d, _ in bm25.query(q, profundidad)] for q in queries]
    if E5 in sistemas:
        sistemas[SISTEMA_HIBRIDO] = [
            fusion_rrf(e5, lexico) for e5, lexico in zip(sistemas[E5], sistemas["BM25 (baseline)"])
        ]

    total = {nombre: metricas(r, anotaciones, args.k) for nombre, r in sistemas.items()}
    tipos = sorted({a.tipo for a in anotaciones})
    por_tipo = {
        tipo: {
            nombre: metricas(
                [r for r, a in zip(rankings, anotaciones) if a.tipo == tipo],
                [a for a in anotaciones if a.tipo == tipo],
                args.k,
            )["MRR"]
            for nombre, rankings in sistemas.items()
        }
        for tipo in tipos
    }
    vacias = [a.id for a in anotaciones if not a.relevant_ids]

    # Detalle por query (solo las que tienen relevant_ids) y comparaciones pareadas.
    evaluadas = [(i, a) for i, a in enumerate(anotaciones) if a.relevant_ids]
    por_query = {
        a.id: {
            nombre: {
                "MRR": round(mrr(r[i], a.relevant_ids), 4),
                f"nDCG@{args.k}": round(ndcg_at_k(r[i], a.relevant_ids, args.k), 4),
            }
            for nombre, r in sistemas.items()
        }
        for i, a in evaluadas
    }
    pares = [
        ("multilingual-e5-base", "BM25 (baseline)"),
        ("multilingual-e5-base", "paraphrase-multilingual-mpnet"),
        ("multilingual-e5-base", "spanish-similarity (BETO)"),
        (SISTEMA_HIBRIDO, "multilingual-e5-base"),
        (SISTEMA_HIBRIDO, "BM25 (baseline)"),
        (E5_TITULO, "multilingual-e5-base"),
        (E5_FRAG, "multilingual-e5-base"),
        (E5_FRAG_LIMPIO, "multilingual-e5-base"),
        (E5_FRAG_LIMPIO, E5_TITULO),
        (E5_FRAG_LIMPIO, E5_FRAG),
        (INDICE_BD, "multilingual-e5-base"),
        (INDICE_BD, E5_TITULO),
        (INDICE_BD, E5_FRAG_LIMPIO),
    ]
    pares = [(a, b) for a, b in pares if a in sistemas and b in sistemas]
    significancia = {
        f"{a} vs {b}": {
            m: bootstrap_pareado(
                [por_query[q][a][m] for q in por_query], [por_query[q][b][m] for q in por_query]
            )
            for m in ("MRR", f"nDCG@{args.k}")
        }
        for a, b in pares
    }

    resultado = {
        "corte": args.corte,
        "corpus": len(ids),
        "queries_evaluadas": len(anotaciones) - len(vacias),
        "queries_vacias": vacias,
        "k": args.k,
        "total": total,
        "mrr_por_tipo": por_tipo,
        "por_query": por_query,
        "significancia": significancia,
        "duracion_s": duraciones,
        "indexado": indexado,
        "rankings": {n: dict(zip([a.id for a in anotaciones], (x[:20] for x in r))) for n, r in sistemas.items()},
    }
    Path(args.json).write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")

    columnas = list(next(iter(total.values())).keys())
    md = [
        (
            f"Corpus congelado: {len(ids)} noticias relevantes (`fecha_scraping < {args.corte}`). "
            f"{resultado['queries_evaluadas']} queries evaluadas; vacías a propósito: {', '.join(vacias)}."
        ),
        "",
        tabla_md(total, columnas),
        "",
        "MRR por tipo de query:",
        "",
        "| Tipo | " + " | ".join(sistemas) + " |",
        "|---|" + "---:|" * len(sistemas),
    ]
    for tipo, fila in por_tipo.items():
        md.append(f"| {tipo} | " + " | ".join(f"{fila[n]:.3f}" for n in sistemas) + " |")
    md += [
        "",
        f"Comparaciones pareadas (bootstrap, 10.000 remuestreos de las {len(por_query)} queries):",
        "",
        "| Comparación | Métrica | Diferencia | IC 95 % | p | Gana / pierde / empata |",
        "|---|---|---:|---|---:|---|",
    ]
    for par, por_metrica in significancia.items():
        for metrica, b in por_metrica.items():
            md.append(
                f"| {par} | {metrica} | {b['diferencia']:+.3f} | [{b['ic95'][0]:+.3f}, {b['ic95'][1]:+.3f}] "
                f"| {b['p']:.3f} | {b['gana']} / {b['pierde']} / {b['empata']} |"
            )
    texto_md = "\n".join(md)
    print("\n" + texto_md)
    if args.md:
        Path(args.md).write_text(texto_md + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
