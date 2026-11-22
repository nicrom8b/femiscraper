"""Revisión humana de la capa 2 (cambio revisar-capa2, fase 1)."""
import importlib.util
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import select, text

from femiscraper.config import settings
from femiscraper.storage.models import NoticiaFragmento, RevisionCapa2
from femiscraper.storage.repository import NoticiaRepository

LLM = "openai/deepseek-v4-flash"
_n = 0


def _nota(
    db_session,
    make_raw_article,
    *,
    clasificacion="relevante",
    tipo_caso=None,
    llm_model=LLM,
    requiere_revision=False,
    fuera_de_jujuy=None,
    score_clasificacion=0.8,
    fecha=date(2026, 1, 1),
    indexada=False,
):
    global _n
    _n += 1
    repo = NoticiaRepository(db_session)
    _, n = repo.guardar(
        make_raw_article(url=f"https://rev-capa2.test/{_n}", titulo=f"Nota {_n}", fecha=fecha)
    )
    n.clasificacion = clasificacion
    n.tipo_caso = tipo_caso
    n.llm_model = llm_model
    n.score_tipo_caso = 0.9 if llm_model else None
    n.requiere_revision = requiere_revision
    n.fuera_de_jujuy = fuera_de_jujuy
    n.score_clasificacion = score_clasificacion
    db_session.flush()
    if indexada:
        repo.guardar_fragmentos(n.id, [("texto", [0.1] * settings.EMBEDDING_DIM)], "m")
    return n


def _revisiones(db_session, noticia_id):
    return list(
        db_session.scalars(select(RevisionCapa2).where(RevisionCapa2.noticia_id == noticia_id))
    )


# --- 1. Datos ---------------------------------------------------------------

def test_backfill_de_la_migracion_marca_manual_la_convencion_anterior(db_session, make_raw_article):
    ruta = Path(__file__).parents[2] / "alembic/versions/0012_revision_capa2.py"
    spec = importlib.util.spec_from_file_location("m0012", ruta)
    m0012 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m0012)
    dorada = _nota(db_session, make_raw_article, tipo_caso="femicidio", llm_model=None)
    del_llm = _nota(db_session, make_raw_article, tipo_caso="femicidio")
    pendiente = _nota(db_session, make_raw_article, tipo_caso=None, llm_model=None)

    db_session.execute(text(m0012.BACKFILL_SQL))
    for n in (dorada, del_llm, pendiente):
        db_session.refresh(n)

    assert dorada.tipo_caso_origen == "manual"
    assert del_llm.tipo_caso_origen == "llm"
    assert pendiente.tipo_caso_origen == "llm"


def test_nota_nueva_nace_con_origen_llm(db_session, make_raw_article):
    n = _nota(db_session, make_raw_article)
    db_session.refresh(n)
    assert n.tipo_caso_origen == "llm"


# --- 2. Protección ----------------------------------------------------------

def test_persistir_extraccion_no_toca_manual_sin_force(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, tipo_caso="femicidio", llm_model=None, fuera_de_jujuy=False)
    n.tipo_caso_origen = "manual"
    db_session.flush()

    repo.persistir_extraccion(
        n.id, tipo_caso="contexto", score_tipo_caso=0.99, llm_model=LLM, fuera_de_jujuy=True
    )

    assert (n.tipo_caso, n.tipo_caso_origen, n.fuera_de_jujuy, n.llm_model) == (
        "femicidio", "manual", False, None,
    )


def test_persistir_extraccion_con_force_pisa_manual_y_vuelve_a_llm(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, tipo_caso="femicidio", llm_model=None)
    n.tipo_caso_origen = "manual"
    db_session.flush()

    repo.persistir_extraccion(
        n.id, tipo_caso="contexto", score_tipo_caso=0.99, llm_model=LLM, force=True
    )

    assert (n.tipo_caso, n.tipo_caso_origen, n.llm_model) == ("contexto", "llm", LLM)


def test_reset_llm_no_toca_manuales(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    corregida = _nota(db_session, make_raw_article, tipo_caso="tentativa", requiere_revision=True)
    rechazo = _nota(db_session, make_raw_article, clasificacion="irrelevante", tipo_caso="no_aplica")
    repo.registrar_revision(corregida.id, accion="corregir", tipo_caso="femicidio",
                            origen="cola_priorizada", revisado_por="t")
    repo.registrar_revision(rechazo.id, accion="confirmar", origen="cola_priorizada",
                            revisado_por="t")
    del_llm = _nota(db_session, make_raw_article, tipo_caso="contexto")

    repo.resetear_extraccion_llm()

    assert (corregida.clasificacion, corregida.tipo_caso) == ("relevante", "femicidio")
    assert (rechazo.clasificacion, rechazo.tipo_caso) == ("irrelevante", "no_aplica")
    assert del_llm.tipo_caso is None


def test_corregida_no_vuelve_a_la_cola_de_extraccion(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, tipo_caso=None, requiere_revision=True)
    repo.registrar_revision(n.id, accion="corregir", tipo_caso="contexto",
                            origen="puntual", revisado_por="t")

    assert n.id not in {x.id for x in repo.cola_relevantes(solo_pendientes=True)}


# --- 3. registrar_revision --------------------------------------------------

def test_corregir_una_duda(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, tipo_caso=None, requiere_revision=True, indexada=True)

    repo.registrar_revision(n.id, accion="corregir", tipo_caso="tentativa",
                            origen="cola_priorizada", revisado_por="jr", nota="apuñalada")

    assert n.tipo_caso == "tentativa"
    assert n.clasificacion == "relevante"
    assert n.tipo_caso_origen == "manual"
    assert n.llm_model is None and n.llm_fecha_extraccion is None and n.score_tipo_caso is None
    assert n.requiere_revision is False
    assert n.embedding_at is not None  # sigue indexada
    [r] = _revisiones(db_session, n.id)
    assert (r.accion, r.origen, r.revisado_por, r.nota) == ("corregir", "cola_priorizada", "jr", "apuñalada")
    assert (r.tipo_caso_anterior, r.requiere_revision_anterior, r.llm_model_anterior) == (None, True, LLM)
    assert (r.clasificacion_nueva, r.tipo_caso_nuevo) == ("relevante", "tentativa")


def test_devolver_un_rechazo(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, clasificacion="irrelevante", tipo_caso="no_aplica")
    n.victimas = [{"nombre": "inventada"}]
    n.vinculo = "pareja"
    db_session.flush()

    repo.registrar_revision(n.id, accion="corregir", tipo_caso="contexto", fuera_de_jujuy=True,
                            origen="muestra_aleatoria", semilla=42, revisado_por="jr")

    assert (n.clasificacion, n.tipo_caso, n.fuera_de_jujuy) == ("relevante", "contexto", True)
    assert n.victimas is None and n.vinculo is None
    assert n.embedding_at is None
    assert n.id in {x.id for x in repo.pendientes_de_embedding()}
    [r] = _revisiones(db_session, n.id)
    assert (r.clasificacion_anterior, r.tipo_caso_anterior, r.semilla) == ("irrelevante", "no_aplica", 42)


def test_corregir_a_femicidio_conserva_ufem(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, tipo_caso="tentativa", fuera_de_jujuy=False)
    n.victimas = [{"nombre": "A"}]
    db_session.flush()

    repo.registrar_revision(n.id, accion="corregir", tipo_caso="femicidio",
                            origen="puntual", revisado_por="jr")

    assert n.victimas == [{"nombre": "A"}]
    assert n.fuera_de_jujuy is False  # sin valor nuevo se conserva


def test_rechazar_a_mano(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, tipo_caso="contexto", fuera_de_jujuy=False, indexada=True)

    repo.registrar_revision(n.id, accion="corregir", tipo_caso="no_aplica",
                            origen="puntual", revisado_por="jr")

    assert (n.clasificacion, n.tipo_caso, n.fuera_de_jujuy) == ("irrelevante", "no_aplica", None)
    assert n.embedding_at is None
    assert list(db_session.scalars(select(NoticiaFragmento).where(NoticiaFragmento.noticia_id == n.id))) == []


def test_confirmar_un_rechazo(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, clasificacion="irrelevante", tipo_caso="no_aplica")

    repo.registrar_revision(n.id, accion="confirmar", origen="muestra_aleatoria", semilla=7,
                            revisado_por="jr")

    assert (n.clasificacion, n.tipo_caso, n.tipo_caso_origen) == ("irrelevante", "no_aplica", "manual")
    [r] = _revisiones(db_session, n.id)
    assert (r.accion, r.tipo_caso_nuevo, r.clasificacion_nueva) == ("confirmar", "no_aplica", "irrelevante")


@pytest.mark.parametrize(
    "estado, kwargs",
    [
        # confirmar algo que no es un rechazo
        (dict(tipo_caso="femicidio"), dict(accion="confirmar", origen="puntual")),
        # corregir una nota que la capa 1 descartó (no es un rechazo de la capa 2)
        (dict(clasificacion="irrelevante", tipo_caso=None, llm_model=None),
         dict(accion="corregir", tipo_caso="femicidio", origen="puntual")),
        # muestra aleatoria sin semilla
        (dict(clasificacion="irrelevante", tipo_caso="no_aplica"),
         dict(accion="confirmar", origen="muestra_aleatoria")),
        # tipo inválido
        (dict(tipo_caso="contexto"), dict(accion="corregir", tipo_caso="otro", origen="puntual")),
        # corregir sin tipo
        (dict(tipo_caso="contexto"), dict(accion="corregir", origen="puntual")),
        # origen inválido
        (dict(tipo_caso="contexto"), dict(accion="corregir", tipo_caso="femicidio", origen="x")),
    ],
)
def test_validaciones_no_modifican_nada(db_session, make_raw_article, estado, kwargs):
    repo = NoticiaRepository(db_session)
    n = _nota(db_session, make_raw_article, **estado)
    antes = (n.clasificacion, n.tipo_caso, n.tipo_caso_origen, n.llm_model)

    with pytest.raises(ValueError):
        repo.registrar_revision(n.id, revisado_por="jr", **kwargs)

    assert (n.clasificacion, n.tipo_caso, n.tipo_caso_origen, n.llm_model) == antes
    assert _revisiones(db_session, n.id) == []


def test_nota_inexistente(db_session):
    with pytest.raises(ValueError):
        NoticiaRepository(db_session).registrar_revision(
            -1, accion="confirmar", origen="puntual", revisado_por="jr"
        )


# --- Colas y muestra ---------------------------------------------------------

def test_cola_dudas_orden_y_salida(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    ctx = _nota(db_session, make_raw_article, tipo_caso="contexto", requiere_revision=True, fecha=date(2026, 5, 1))
    fem_vieja = _nota(db_session, make_raw_article, tipo_caso="femicidio", requiere_revision=True, fecha=date(2026, 1, 1))
    fem_nueva = _nota(db_session, make_raw_article, tipo_caso="femicidio", requiere_revision=True, fecha=date(2026, 3, 1))
    sin_tipo = _nota(db_session, make_raw_article, tipo_caso=None, requiere_revision=True, fecha=date(2025, 1, 1))
    ten = _nota(db_session, make_raw_article, tipo_caso="tentativa", requiere_revision=True)
    segura = _nota(db_session, make_raw_article, tipo_caso="femicidio", requiere_revision=False)
    mias = {ctx.id, fem_vieja.id, fem_nueva.id, sin_tipo.id, ten.id, segura.id}

    orden = [n.id for n in repo.cola_dudas() if n.id in mias]
    assert orden == [sin_tipo.id, fem_nueva.id, fem_vieja.id, ten.id, ctx.id]

    repo.registrar_revision(ten.id, accion="corregir", tipo_caso="tentativa", origen="cola_priorizada", revisado_por="t")
    assert ten.id not in {n.id for n in repo.cola_dudas()}


def test_cola_rechazos_por_score_de_capa1(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    baja = _nota(db_session, make_raw_article, clasificacion="irrelevante", tipo_caso="no_aplica", score_clasificacion=0.51)
    alta = _nota(db_session, make_raw_article, clasificacion="irrelevante", tipo_caso="no_aplica", score_clasificacion=0.97)
    media = _nota(db_session, make_raw_article, clasificacion="irrelevante", tipo_caso="no_aplica", score_clasificacion=0.70)
    mias = {baja.id, alta.id, media.id}

    assert [n.id for n in repo.cola_rechazos() if n.id in mias] == [alta.id, media.id, baja.id]

    repo.registrar_revision(alta.id, accion="confirmar", origen="cola_priorizada", revisado_por="t")
    assert alta.id not in {n.id for n in repo.cola_rechazos()}


def test_muestra_reproducible_y_solo_rechazos_del_llm(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    rechazos = [
        _nota(db_session, make_raw_article, clasificacion="irrelevante", tipo_caso="no_aplica")
        for _ in range(8)
    ]
    mias = {n.id for n in rechazos}
    repo.registrar_revision(rechazos[0].id, accion="confirmar", origen="puntual", revisado_por="t")

    def muestra(semilla):
        return [n.id for n in repo.muestra_rechazos(semilla, n=100_000) if n.id in mias]

    a, b, c = muestra(42), muestra(42), muestra(43)
    assert a == b
    assert a != c
    assert sorted(a) == sorted(mias - {rechazos[0].id})
    assert len(repo.muestra_rechazos(42, n=3)) == 3


def test_correcciones_para_exportar(db_session, make_raw_article):
    repo = NoticiaRepository(db_session)
    devuelta = _nota(db_session, make_raw_article, clasificacion="irrelevante", tipo_caso="no_aplica")
    confirmada = _nota(db_session, make_raw_article, clasificacion="irrelevante", tipo_caso="no_aplica")
    corregida = _nota(db_session, make_raw_article, tipo_caso="femicidio")
    repo.registrar_revision(devuelta.id, accion="corregir", tipo_caso="contexto", origen="puntual",
                            revisado_por="t", nota="primera")
    repo.registrar_revision(devuelta.id, accion="corregir", tipo_caso="tentativa", origen="puntual",
                            revisado_por="t", nota="segunda")
    repo.registrar_revision(confirmada.id, accion="confirmar", origen="puntual", revisado_por="t")
    repo.registrar_revision(corregida.id, accion="corregir", tipo_caso="contexto", origen="puntual",
                            revisado_por="t")

    filas = {f.id: f for f in repo.correcciones_para_exportar()}

    assert filas[devuelta.id].tipo_caso == "tentativa"
    assert filas[devuelta.id].nota == "segunda"
    assert confirmada.id not in filas
    assert filas[corregida.id].tipo_caso == "contexto"
