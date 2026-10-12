"""Corre el set de preguntas de evaluación de la generación contra el chatbot.

La generación del RAG ocurre en el chatbot Siempre Vivas, no en femiscraper: este
script le hace cada pregunta de `data/eval_generacion.json` por `/api/chat/stream`
y guarda, por pregunta, las tools usadas, las noticias citadas, la respuesta y la
latencia. La revisión de precisión factual se hace después, contra el corpus.

Cada pregunta abre una conversación nueva con un `anonymous_id` propio, para
poder excluirlas de las estadísticas del chatbot.

Uso:
    python scripts/evaluar_generacion_chatbot.py --json salida.json \
        [--url https://chat.siempre-vivas.com] [--anon-id eval-tf7-AAAA-MM-DD]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from datetime import date


def preguntar(url: str, anon_id: str, pregunta: str) -> dict:
    # curl y no httpx: el endpoint es SSE y así no suma dependencias al script.
    inicio = time.time()
    salida = subprocess.run(
        [
            "curl", "-sN", "-m", "180", "-X", "POST", f"{url}/api/chat/stream",
            "-H", "Content-Type: application/json",
            "-d", json.dumps({"message": pregunta, "anonymous_id": anon_id}),
        ],
        capture_output=True,
        text=True,
    ).stdout
    eventos = [json.loads(linea[6:]) for linea in salida.splitlines() if linea.startswith("data: ")]
    fin = [e for e in eventos if e["type"] == "done"]
    return {
        "tools": sorted({e.get("tool") for e in eventos if e["type"] == "status"}),
        "fuentes": [s for e in eventos if e["type"] == "sources" for s in e["sources"]],
        "respuesta": fin[0]["text"] if fin else None,
        "seg": round(time.time() - inicio, 1),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preguntas", default="data/eval_generacion.json")
    parser.add_argument("--url", default="https://chat.siempre-vivas.com")
    parser.add_argument("--anon-id", default=f"eval-tf7-{date.today().isoformat()}")
    parser.add_argument("--json", required=True, help="archivo de salida")
    args = parser.parse_args()

    resultados = []
    for p in json.load(open(args.preguntas, encoding="utf-8")):
        r = {**p, **preguntar(args.url, args.anon_id, p["q"])}
        resultados.append(r)
        print(f"{p['id']}  {r['seg']:5.1f} s  fuentes={len(r['fuentes']):3d}  {r['tools']}", flush=True)

    with open(args.json, "w", encoding="utf-8") as f:
        json.dump(resultados, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
