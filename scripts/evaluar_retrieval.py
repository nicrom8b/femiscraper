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

Ver `docs/eval_retrieval.md` para la definición de cada métrica y las referencias.

Uso (necesita el extra `ml`, p.ej. dentro de la imagen serve):
    python scripts/evaluar_retrieval.py --json salida.json [--md salida.md] [--k 5]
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


def cargar_corpus(corte: date) -> tuple[list[int], list[str]]:
    with SessionLocal() as session:
        filas = session.execute(
            select(Noticia.id, Noticia.contenido)
            .where(Noticia.clasificacion == "relevante", Noticia.fecha_scraping < corte)
            .order_by(Noticia.id)
        ).all()
    # Igual que el pipeline de producción: se embebe solo el contenido.
    return [f.id for f in filas], [f.contenido or "" for f in filas]


def rankear_embeddings(cfg: dict, ids: list[int], textos: list[str], queries: list[str], k: int) -> tuple[list[list[int]], float]:
    inicio = time.monotonic()
    embedder = LocalEmbedder(
        cfg["model_id"],
        dim=cfg["dim"],
        passage_prefix=cfg.get("passage_prefix", ""),
        query_prefix=cfg.get("query_prefix", ""),
        device="cpu",
    )
    corpus = np.asarray(embedder.embed_documents(textos), dtype=np.float32)
    corpus /= np.linalg.norm(corpus, axis=1, keepdims=True) + 1e-9
    rankings = []
    for q in queries:
        v = np.asarray(embedder.embed_query(q), dtype=np.float32)
        v /= np.linalg.norm(v) + 1e-9
        orden = np.argsort(-(corpus @ v))[:k]
        rankings.append([ids[i] for i in orden])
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
    args = parser.parse_args()

    anotaciones = load_eval_set(Path(args.eval_set))
    queries = [a.query for a in anotaciones]
    ids, textos = cargar_corpus(date.fromisoformat(args.corte))
    print(f"Corpus congelado: {len(ids)} noticias relevantes (fecha_scraping < {args.corte})")

    faltan = sorted({i for a in anotaciones for i in a.relevant_ids} - set(ids))
    if faltan:
        print(f"⚠️  relevant_ids fuera del corpus congelado (no se pueden recuperar): {faltan}")

    # Rankings profundos para que la fusión RRF tenga material; las métricas usan k.
    profundidad = max(args.k, 50)
    sistemas: dict[str, list[list[int]]] = {}
    duraciones: dict[str, float] = {}
    for cfg in MODELOS:
        sistemas[cfg["nombre"]], duraciones[cfg["nombre"]] = rankear_embeddings(
            cfg, ids, textos, queries, profundidad
        )
        print(f"  {cfg['nombre']}: {duraciones[cfg['nombre']]:.0f} s")
    bm25 = BM25Index(list(zip(ids, textos)))
    sistemas["BM25 (baseline)"] = [[d for d, _ in bm25.query(q, profundidad)] for q in queries]
    sistemas[SISTEMA_HIBRIDO] = [
        fusion_rrf(e5, lexico)
        for e5, lexico in zip(sistemas["multilingual-e5-base"], sistemas["BM25 (baseline)"])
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
    ]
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
