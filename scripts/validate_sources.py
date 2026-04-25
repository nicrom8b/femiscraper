#!/usr/bin/env python3
"""validate_sources.py — change: validate-sources

Hace GET a las 10 URLs de sección policiales listadas en openspec/specs/scraping.md,
guarda un snapshot HTML de cada listado en tests/fixtures/html/<fuente>/listado.html,
verifica si los selectores de openspec/references/crashscraper-patterns.md siguen
matcheando, y genera un reporte en docs/validacion-fuentes-<RUN_DATE>.md.

Standalone — no importa nada de femiscraper/. Puede correr antes de que exista
cualquier infraestructura de scrapers o base de datos.

Uso:
    uv run python scripts/validate_sources.py

Código de salida:
    0 — todos los medios respondieron HTTP 2xx
    1 — al menos un medio falló o devolvió error HTTP
"""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import urllib3
import requests
from bs4 import BeautifulSoup

# macOS uv python no incluye certs del sistema — deshabilitamos verify para este
# script de reconocimiento (no maneja datos sensibles, solo GETs de lectura pública).
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
TIMEOUT = 15
DELAY_BETWEEN = 1.5
RUN_DATE = "2026-04-19"

REPO_ROOT = Path(__file__).parent.parent
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures" / "html"
DOCS_DIR = REPO_ROOT / "docs"
CRASHSCRAPER_REF = REPO_ROOT / "openspec" / "references" / "crashscraper-patterns.md"

# ---------------------------------------------------------------------------
# Fuentes
# ---------------------------------------------------------------------------


@dataclass
class Source:
    fuente_id: str
    nombre: str
    url: str
    # CSS selector para verificar el listado; None = sin referencia previa
    selector: str | None


SOURCES: list[Source] = [
    Source(
        "eltribuno",
        "El Tribuno Jujuy",
        "https://www.eltribuno.com/jujuy/policiales",
        "article, .article-item",
    ),
    Source(
        "portaldelnorte",
        "Portal del Norte",
        "https://portaldelnorte.com/category/policiales",
        None,
    ),
    Source(
        "elsubmarino",
        "El Submarino",
        "https://elsubmarinojujuy.com.ar/tag/policial/",
        "div.post-listing article.item-list",
    ),
    Source(
        "somosjujuy",
        "Somos Jujuy",
        "https://www.somosjujuy.com.ar/policiales/",
        "a[href*='/policiales/']",
    ),
    Source(
        "jujuyalmomento",
        "Jujuy al Momento",
        "https://www.jujuyalmomento.com/contenidos/policiales.html",
        "a[href*='-n']",
    ),
    Source(
        "pregon",
        "Pregón",
        "https://www.pregon.com.ar/Policial",
        "h4.titulo",
    ),
    Source(
        "jujuynoticias",
        "Jujuy Noticias",
        "https://jujuynoticias.com.ar/category/policiales",
        None,
    ),
    Source(
        "todojujuy",
        "Todo Jujuy",
        "https://www.todojujuy.com/policiales",
        "a[href*='n']",
    ),
    Source(
        "quepasajujuy",
        "Qué Pasa Jujuy",
        "https://www.quepasajujuy.com.ar/category/policiales",
        None,
    ),
    Source(
        "jujuyaldia",
        "Jujuy al Día",
        "https://www.jujuyaldia.com.ar/category/policiales",
        None,
    ),
]

# Pistas para implementación de scrapers sin referencia previa (inspeccionadas manualmente)
IMPLEMENTATION_HINTS: dict[str, str] = {
    "portaldelnorte": (
        "Selector candidato: `div.mvp-post-add-story a`. URLs WordPress `https://portaldelnorte.com/[slug]/`. "
        "Sin JSON-LD. Sin paginación visible en snapshot (posiblemente AJAX)."
    ),
    "jujuynoticias": (
        "Selector: `a.vw-post-box__link` dentro de `div.vw-post-box` (9 artículos por página). "
        "URLs con fecha: `https://www.jujuynoticias.com.ar/YYYY/MM/DD/[slug]/`. "
        "CollectionPage JSON-LD pero sin artículos. Paginación puede ser AJAX."
    ),
    "quepasajujuy": (
        "Selector: `article.item.news.withlink` (5 artículos). URLs relativas `/policiales/[slug]/`. "
        "WebPage JSON-LD de sección. Sin paginación visible en snapshot."
    ),
    "jujuyaldia": (
        "Selector: `article.l-post.small-post` (6 artículos). URLs WordPress con fecha: "
        "`https://www.jujuyaldia.com.ar/YYYY/MM/DD/[slug]/`. Paginación estándar WP (`/page/N/`). "
        "⚠️ Requiere User-Agent browser (REQ-SCR-04). JSON-LD wrapper vacío — parsear HTML directamente."
    ),
}

# ---------------------------------------------------------------------------
# Tipos de resultado
# ---------------------------------------------------------------------------


@dataclass
class FetchResult:
    source: Source
    http_status: int | None
    response_size_bytes: int
    elapsed_ms: int
    html: str | None
    error: str | None
    selector_matches: int = field(default=-1)  # -1 = no evaluado / n/a
    patron_aplica: str = field(default="")
    recomendacion: str = field(default="")


# ---------------------------------------------------------------------------
# Funciones principales
# ---------------------------------------------------------------------------


def fetch_one(session: requests.Session, source: Source) -> FetchResult:
    try:
        t0 = time.monotonic()
        resp = session.get(source.url, timeout=TIMEOUT, verify=False)
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        return FetchResult(
            source=source,
            http_status=resp.status_code,
            response_size_bytes=len(resp.content),
            elapsed_ms=elapsed_ms,
            html=resp.text if resp.ok else None,
            error=None if resp.ok else f"HTTP {resp.status_code}",
        )
    except requests.RequestException as exc:
        return FetchResult(
            source=source,
            http_status=None,
            response_size_bytes=0,
            elapsed_ms=0,
            html=None,
            error=str(exc),
        )


def save_snapshot(fuente_id: str, html: str) -> None:
    dest = FIXTURES_DIR / fuente_id / "listado.html"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(html, encoding="utf-8")


def check_selector(html: str, selector: str | None) -> int:
    if selector is None:
        return -1
    soup = BeautifulSoup(html, "html.parser")
    return len(soup.select(selector))


def _compute_patron(result: FetchResult) -> tuple[str, str]:
    if result.error or result.http_status is None or result.http_status >= 400:
        return "n/a - error", "medio caído - investigar antes de implementar"

    if result.source.selector is None:
        return "n/a - reimplementar", "reimplementar desde cero (sin referencia previa)"

    if result.selector_matches >= 1:
        return "probable ✅", "usar patrón crashscraper"
    else:
        return "no ⚠️", "reimplementar - HTML cambió"


def _status_symbol(result: FetchResult) -> str:
    if result.error or (result.http_status and result.http_status >= 400):
        return "❌"
    if result.patron_aplica.startswith("probable"):
        return "✅"
    return "⚠️"


# ---------------------------------------------------------------------------
# Reporte markdown
# ---------------------------------------------------------------------------


def build_report(results: list[FetchResult], run_ts: str) -> str:
    try:
        import importlib.metadata as _m

        req_ver = _m.version("requests")
    except Exception:
        req_ver = "?"
    try:
        bs4_ver = _m.version("beautifulsoup4")
    except Exception:
        bs4_ver = "?"

    lines = [
        f"# Validación de fuentes — femiscraper",
        f"",
        f"**Fecha:** {RUN_DATE}  ",
        f"**Timestamp:** {run_ts}  ",
        f"**User-Agent:** `{USER_AGENT}`  ",
        f"**requests:** {req_ver} · **beautifulsoup4:** {bs4_ver}",
        f"",
        f"## Matriz de resultados",
        f"",
        "| Medio | ID fuente | URL probada | HTTP | size_bytes | elapsed_ms | patron_aplica | sel_matches | recomendación |",
        "|---|---|---|---|---|---|---|---|---|",
    ]

    for r in results:
        http_str = str(r.http_status) if r.http_status else f"ERR"
        sel_str = str(r.selector_matches) if r.selector_matches >= 0 else "n/a"
        lines.append(
            f"| {r.source.nombre} | `{r.source.fuente_id}` | {r.source.url} "
            f"| {http_str} | {r.response_size_bytes} | {r.elapsed_ms} "
            f"| {r.patron_aplica} | {sel_str} | {r.recomendacion} |"
        )

    ok = sum(1 for r in results if r.http_status and r.http_status < 400)
    divergencia = sum(1 for r in results if r.patron_aplica.startswith("no"))
    caidos = sum(1 for r in results if not r.http_status or r.http_status >= 400)

    lines += [
        "",
        "## Resumen",
        "",
        f"- **OK (2xx):** {ok}/10",
        f"- **Con divergencia de patrón:** {divergencia}",
        f"- **Caídos / sin respuesta:** {caidos}",
        "",
        "## Notas por medio",
        "",
    ]

    for r in results:
        sym = _status_symbol(r)
        lines.append(f"### {sym} {r.source.nombre} (`{r.source.fuente_id}`)")
        lines.append("")
        if r.error:
            lines.append(f"**Error:** `{r.error}`")
        else:
            lines.append(f"- HTTP: {r.http_status}")
            lines.append(f"- Tamaño: {r.response_size_bytes:,} bytes")
            lines.append(f"- Tiempo: {r.elapsed_ms} ms")
            lines.append(f"- Patrón aplica: {r.patron_aplica}")
            lines.append(f"- Selector usado: `{r.source.selector or 'N/A'}`")
            lines.append(f"- Matches: {r.selector_matches if r.selector_matches >= 0 else 'n/a'}")
            lines.append(f"- Snapshot: `tests/fixtures/html/{r.source.fuente_id}/listado.html`")
            if r.source.fuente_id in IMPLEMENTATION_HINTS:
                lines.append(f"- **Pista para scraper:** {IMPLEMENTATION_HINTS[r.source.fuente_id]}")
        lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Actualización de crashscraper-patterns.md
# ---------------------------------------------------------------------------


def update_crashscraper_table(results: list[FetchResult]) -> None:
    content = CRASHSCRAPER_REF.read_text(encoding="utf-8")

    header = "| Medio | URL femiscraper probada | HTTP | Selectores OK | Divergencias observadas | Fecha verificación |"
    sep = "|---|---|---|---|---|---|"

    rows = []
    for r in results:
        sym = _status_symbol(r)
        http_str = str(r.http_status) if r.http_status else "ERR"
        div = ""
        if r.patron_aplica.startswith("no"):
            div = "Selector no matchea — HTML cambió"
        elif r.error:
            div = r.error
        rows.append(
            f"| {r.source.nombre} | {r.source.url} | {http_str} | {sym} | {div} | {RUN_DATE} |"
        )

    new_table = "\n".join([header, sep] + rows)

    # Reemplazar bloque entre el header de la tabla y el fin del archivo
    if header in content:
        before = content[: content.index(header)]
        content = before + new_table + "\n\n> Los últimos cuatro medios **no tienen referencia en CrashScraper** — se implementan desde cero a partir de inspección manual del HTML durante `validate-sources`.\n"
    else:
        content += "\n\n" + new_table + "\n"

    CRASHSCRAPER_REF.write_text(content, encoding="utf-8")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    run_ts = datetime.now(timezone.utc).isoformat()
    results: list[FetchResult] = []

    for i, source in enumerate(SOURCES):
        print(f"[{i+1:02d}/10] {source.nombre}  {source.url} ...", end=" ", flush=True)
        result = fetch_one(session, source)

        if result.html:
            result.selector_matches = check_selector(result.html, source.selector)
            save_snapshot(source.fuente_id, result.html)
            print(f"HTTP {result.http_status}  {result.response_size_bytes:,}b  {result.elapsed_ms}ms  sel={result.selector_matches}")
        else:
            print(f"FALLO — {result.error}")

        result.patron_aplica, result.recomendacion = _compute_patron(result)
        results.append(result)

        if i < len(SOURCES) - 1:
            time.sleep(DELAY_BETWEEN)

    # Reporte
    DOCS_DIR.mkdir(exist_ok=True)
    report_path = DOCS_DIR / f"validacion-fuentes-{RUN_DATE}.md"
    report_path.write_text(build_report(results, run_ts), encoding="utf-8")
    print(f"\nReporte: {report_path.relative_to(REPO_ROOT)}")

    # Actualizar tabla en crashscraper-patterns.md
    update_crashscraper_table(results)
    print(f"Tabla actualizada: openspec/references/crashscraper-patterns.md")

    # Exit code
    all_ok = all(r.http_status and r.http_status < 400 for r in results)
    if not all_ok:
        failed = [r.source.fuente_id for r in results if not r.http_status or r.http_status >= 400]
        print(f"\n⚠️  Medios con fallo: {', '.join(failed)}")
        return 1
    print("\n✅  Todos los medios respondieron 2xx")
    return 0


if __name__ == "__main__":
    sys.exit(main())
