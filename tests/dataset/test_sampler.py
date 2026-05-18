import csv
from datetime import date

from femiscraper.dataset.sampler import DatasetSampler, FuenteStats
from femiscraper.storage.models import Noticia
from femiscraper.storage.repository import NoticiaRepository


def _bulk_insert(db_session, make_raw_article, fuente: str, count: int) -> None:
    repo = NoticiaRepository(db_session)
    for i in range(count):
        repo.guardar(make_raw_article(
            url=f"https://sampler-test.com/{fuente}/{i}",
            fuente=fuente,
        ))
    db_session.flush()


def _make_noticia(**kwargs) -> Noticia:
    defaults = {
        "id": 1,
        "fuente": "test",
        "fecha": date(2025, 3, 1),
        "url": "https://example.com/1",
        "titulo": "Titulo",
        "contenido": "Contenido.",
        "clasificacion": "sin_clasificar",
        "embeddings_ok": False,
    }
    defaults.update(kwargs)
    return Noticia(**defaults)


def test_sample_exactly_n(db_session, make_raw_article):
    _bulk_insert(db_session, make_raw_article, "sample_exacta", 50)
    sampler = DatasetSampler(NoticiaRepository(db_session), n=10, seed=42)
    result = sampler.sample(fuente="sample_exacta")
    assert len(result) == 10


def test_sample_less_than_n(db_session, make_raw_article, tmp_path):
    _bulk_insert(db_session, make_raw_article, "sample_poca", 5)
    sampler = DatasetSampler(NoticiaRepository(db_session), n=30, seed=42)
    noticias = sampler.sample(fuente="sample_poca")
    assert len(noticias) == 5
    result = sampler.export_csv(noticias, tmp_path / "out.csv")
    assert "sample_poca" in result.fuentes_chicas


def test_sample_empty_fuente(db_session, tmp_path):
    sampler = DatasetSampler(NoticiaRepository(db_session), n=30, seed=42)
    noticias = sampler.sample(fuente="sample_vacia")
    assert noticias == []
    result = sampler.export_csv(noticias, tmp_path / "out.csv")
    assert "sample_vacia" in result.fuentes_chicas


def test_sample_reproducible(db_session, make_raw_article):
    _bulk_insert(db_session, make_raw_article, "sample_repro", 50)
    sampler = DatasetSampler(NoticiaRepository(db_session), n=10, seed=42)
    ids_1 = sorted(n.id for n in sampler.sample(fuente="sample_repro"))
    ids_2 = sorted(n.id for n in sampler.sample(fuente="sample_repro"))
    assert ids_1 == ids_2


def test_sample_different_seeds(db_session, make_raw_article):
    _bulk_insert(db_session, make_raw_article, "sample_seeds", 50)
    repo = NoticiaRepository(db_session)
    ids_42 = sorted(n.id for n in DatasetSampler(repo, n=10, seed=42).sample(fuente="sample_seeds"))
    ids_99 = sorted(n.id for n in DatasetSampler(repo, n=10, seed=99).sample(fuente="sample_seeds"))
    assert ids_42 != ids_99


def test_sample_fuente_filter(db_session, make_raw_article):
    _bulk_insert(db_session, make_raw_article, "filtro_a", 20)
    _bulk_insert(db_session, make_raw_article, "filtro_b", 20)
    sampler = DatasetSampler(NoticiaRepository(db_session), n=10, seed=42)
    result = sampler.sample(fuente="filtro_a")
    assert all(n.fuente == "filtro_a" for n in result)


def test_export_csv_columns(db_session, tmp_path):
    sampler = DatasetSampler(NoticiaRepository(db_session), n=30, seed=42)
    output = tmp_path / "test.csv"
    sampler.export_csv([_make_noticia()], output)
    with output.open(encoding="utf-8-sig") as f:
        header = next(csv.reader(f))
    assert header == ["id", "fuente", "fecha", "url", "titulo", "contenido", "etiqueta", "notas"]


def test_export_csv_encoding(db_session, tmp_path):
    noticia = _make_noticia(
        titulo="Femicidio en Jujuy: murió la víctima",
        contenido="Niña hallada en Yala.",
    )
    sampler = DatasetSampler(NoticiaRepository(db_session), n=30, seed=42)
    output = tmp_path / "test.csv"
    sampler.export_csv([noticia], output)
    assert output.read_bytes()[:3] == b"\xef\xbb\xbf"
    assert "víctima" in output.read_text(encoding="utf-8-sig")


def test_export_csv_contenido_truncado(db_session, tmp_path):
    noticia = _make_noticia(contenido="x" * 1500)
    sampler = DatasetSampler(NoticiaRepository(db_session), n=30, seed=42)
    output = tmp_path / "out.csv"
    sampler.export_csv([noticia], output)
    with output.open(encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    assert len(rows[1][5]) == 1000


def test_export_csv_orden(db_session, tmp_path):
    noticias = [
        _make_noticia(id=1, fuente="b", fecha=date(2025, 1, 1), url="https://b/1"),
        _make_noticia(id=2, fuente="a", fecha=date(2025, 3, 1), url="https://a/2"),
        _make_noticia(id=3, fuente="a", fecha=date(2025, 1, 1), url="https://a/3"),
        _make_noticia(id=4, fuente="b", fecha=date(2025, 6, 1), url="https://b/4"),
    ]
    sampler = DatasetSampler(NoticiaRepository(db_session), n=30, seed=42)
    output = tmp_path / "test.csv"
    sampler.export_csv(noticias, output)
    with output.open(encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))[1:]
    assert [r[1] for r in rows] == ["a", "a", "b", "b"]
    assert [r[2] for r in rows if r[1] == "a"] == ["2025-03-01", "2025-01-01"]


# --- nuevos tests (5.2 – 5.5) ---

def test_sample_default_n_es_48(db_session, make_raw_article):
    _bulk_insert(db_session, make_raw_article, "sample_n48_big", 100)
    repo = NoticiaRepository(db_session)
    sampler = DatasetSampler(repo)
    noticias = sampler.sample(fuente="sample_n48_big")
    assert len(noticias) == 48


def test_sample_fuente_chica_sin_warning(db_session, make_raw_article, tmp_path):
    _bulk_insert(db_session, make_raw_article, "sample_chica_13", 13)
    repo = NoticiaRepository(db_session)
    sampler = DatasetSampler(repo, n=48, seed=42)
    noticias = sampler.sample(fuente="sample_chica_13")
    result = sampler.export_csv(noticias, tmp_path / "out.csv")
    stats = result.por_fuente[0]
    assert stats == FuenteStats(fuente="sample_chica_13", disponibles=13, muestreados=13, todas=True)
    assert "sample_chica_13" in result.fuentes_chicas


def test_sample_fuente_vacia(db_session, tmp_path):
    repo = NoticiaRepository(db_session)
    sampler = DatasetSampler(repo, n=48, seed=42)
    noticias = sampler.sample(fuente="sample_vacia_xyz")
    result = sampler.export_csv(noticias, tmp_path / "out.csv")
    stats = result.por_fuente[0]
    assert stats == FuenteStats(fuente="sample_vacia_xyz", disponibles=0, muestreados=0, todas=True)
    assert "sample_vacia_xyz" in result.fuentes_chicas


def test_sample_total_corpus_actual(db_session, make_raw_article, tmp_path, monkeypatch):
    prefix = "tcorp_"
    corpus_real = {
        "todojujuy": 595,
        "somosjujuy": 337,
        "jujuyaldia": 193,
        "pregon": 167,
        "eltribuno": 77,
        "jujuyalmomento": 64,
        "quepasajujuy": 63,
        "elsubmarino": 32,
        "portaldelnorte": 17,
        "jujuynoticias": 13,
    }
    corpus = {prefix + k: v for k, v in corpus_real.items()}

    import femiscraper.dataset.sampler as sampler_mod
    monkeypatch.setattr(sampler_mod, "_FUENTES_DEFAULT", tuple(corpus.keys()))

    for fuente, count in corpus.items():
        _bulk_insert(db_session, make_raw_article, fuente, count)

    repo = NoticiaRepository(db_session)
    sampler = DatasetSampler(repo, n=48, seed=42)
    noticias = sampler.sample()
    result = sampler.export_csv(noticias, tmp_path / "out.csv")

    assert 390 <= result.total <= 410
    assert set(result.fuentes_chicas) == {
        prefix + "elsubmarino",
        prefix + "portaldelnorte",
        prefix + "jujuynoticias",
    }
