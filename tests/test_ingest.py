from __future__ import annotations

import pytest


class TestStageResult:
    def test_construccion_basica(self) -> None:
        from femiscraper.ingest import StageResult

        result = StageResult(
            nombre="scrape",
            ok=True,
            intentos=1,
            duracion_s=1.5,
            detalle={"guardadas": 5, "duplicadas": 2},
        )

        assert result.nombre == "scrape"
        assert result.ok is True
        assert result.intentos == 1
        assert result.duracion_s == 1.5
        assert result.detalle == {"guardadas": 5, "duplicadas": 2}


class TestIngestStats:
    def test_ok_true_cuando_todos_los_stages_ok(self) -> None:
        from femiscraper.ingest import IngestStats, StageResult

        stages = [
            StageResult(nombre="scrape", ok=True, intentos=1, duracion_s=1.0, detalle={}),
            StageResult(nombre="classify", ok=True, intentos=1, duracion_s=1.0, detalle={}),
            StageResult(nombre="embed", ok=True, intentos=1, duracion_s=1.0, detalle={}),
        ]
        stats = IngestStats(stages=stages, skipped=False, duracion_total_s=3.0)

        assert stats.ok is True

    def test_ok_false_cuando_un_stage_fallo(self) -> None:
        from femiscraper.ingest import IngestStats, StageResult

        stages = [
            StageResult(nombre="scrape", ok=False, intentos=2, duracion_s=1.0, detalle={}),
        ]
        stats = IngestStats(stages=stages, skipped=False, duracion_total_s=1.0)

        assert stats.ok is False

    def test_skipped_sin_stages(self) -> None:
        from femiscraper.ingest import IngestStats

        stats = IngestStats(stages=[], skipped=True, duracion_total_s=0.0)

        assert stats.skipped is True
        assert stats.stages == []
        assert stats.ok is True


class TestIngestPipelineSequencing:
    def test_todos_los_stages_ok(self) -> None:
        from femiscraper.ingest import IngestPipeline

        stages = [
            ("scrape", lambda: {"guardadas": 5}),
            ("classify", lambda: {"clasificadas": 5}),
            ("embed", lambda: {"embebidas": 5}),
        ]
        pipeline = IngestPipeline(stages, retries=0, backoff_base=0, sleep=lambda s: None)
        stats = pipeline.run()

        assert stats.ok is True
        assert stats.skipped is False
        assert [s.nombre for s in stats.stages] == ["scrape", "classify", "embed"]
        assert all(s.ok for s in stats.stages)
        assert stats.stages[0].detalle == {"guardadas": 5}

    def test_fallo_en_primer_stage_aborta_los_siguientes(self) -> None:
        from femiscraper.ingest import IngestPipeline

        calls: list[str] = []

        def scrape() -> dict[str, int]:
            calls.append("scrape")
            raise RuntimeError("boom")

        def classify() -> dict[str, int]:
            calls.append("classify")
            return {}

        def embed() -> dict[str, int]:
            calls.append("embed")
            return {}

        stages = [("scrape", scrape), ("classify", classify), ("embed", embed)]
        pipeline = IngestPipeline(stages, retries=0, backoff_base=0, sleep=lambda s: None)
        stats = pipeline.run()

        assert calls == ["scrape"]
        assert stats.ok is False
        assert len(stats.stages) == 1
        assert stats.stages[0].nombre == "scrape"
        assert stats.stages[0].ok is False


class TestIngestPipelineRetry:
    def test_reintento_rescata_fallo_transitorio(self) -> None:
        from femiscraper.ingest import IngestPipeline

        attempts = {"n": 0}

        def flaky() -> dict[str, int]:
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise RuntimeError("transient")
            return {"ok": 1}

        stages = [("scrape", flaky), ("classify", lambda: {})]
        pipeline = IngestPipeline(stages, retries=1, backoff_base=1.0, sleep=lambda s: None)
        stats = pipeline.run()

        assert stats.ok is True
        assert stats.stages[0].intentos == 2
        assert [s.nombre for s in stats.stages] == ["scrape", "classify"]

    def test_agota_reintentos_y_aborta(self) -> None:
        from femiscraper.ingest import IngestPipeline

        calls: list[str] = []

        def always_fails() -> dict[str, int]:
            calls.append("scrape")
            raise RuntimeError("boom")

        stages = [("scrape", always_fails), ("classify", lambda: {})]
        pipeline = IngestPipeline(stages, retries=2, backoff_base=1.0, sleep=lambda s: None)
        stats = pipeline.run()

        assert len(calls) == 3
        assert stats.ok is False
        assert stats.stages[0].intentos == 3
        assert len(stats.stages) == 1

    def test_backoff_exponencial_un_reintento(self) -> None:
        from femiscraper.ingest import IngestPipeline

        sleeps: list[float] = []
        attempts = {"n": 0}

        def flaky() -> dict[str, int]:
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise RuntimeError("transient")
            return {}

        stages = [("scrape", flaky)]
        pipeline = IngestPipeline(stages, retries=1, backoff_base=30.0, sleep=sleeps.append)
        pipeline.run()

        assert sleeps == [30.0]

    def test_backoff_exponencial_dos_reintentos(self) -> None:
        from femiscraper.ingest import IngestPipeline

        sleeps: list[float] = []
        attempts = {"n": 0}

        def flaky() -> dict[str, int]:
            attempts["n"] += 1
            if attempts["n"] < 3:
                raise RuntimeError("transient")
            return {}

        stages = [("scrape", flaky)]
        pipeline = IngestPipeline(stages, retries=2, backoff_base=30.0, sleep=sleeps.append)
        pipeline.run()

        assert sleeps == [30.0, 60.0]

    def test_keyboard_interrupt_no_se_reintenta(self) -> None:
        from femiscraper.ingest import IngestPipeline

        calls: list[str] = []

        def interrupted() -> dict[str, int]:
            calls.append("scrape")
            raise KeyboardInterrupt()

        stages = [("scrape", interrupted)]
        pipeline = IngestPipeline(stages, retries=2, backoff_base=1.0, sleep=lambda s: None)

        with pytest.raises(KeyboardInterrupt):
            pipeline.run()

        assert len(calls) == 1


class TestIngestPipelineLock:
    def test_lock_ocupado_skip_limpio(self) -> None:
        from contextlib import contextmanager

        from femiscraper.ingest import IngestPipeline

        @contextmanager
        def fake_lock_factory():
            yield False

        calls: list[str] = []
        stages = [("scrape", lambda: (calls.append("scrape"), {})[1])]
        pipeline = IngestPipeline(stages, lock_factory=fake_lock_factory)
        stats = pipeline.run()

        assert stats.skipped is True
        assert stats.stages == []
        assert calls == []

    def test_lock_disponible_corre_stages(self) -> None:
        from contextlib import contextmanager

        from femiscraper.ingest import IngestPipeline

        @contextmanager
        def fake_lock_factory():
            yield True

        stages = [("scrape", lambda: {"guardadas": 1})]
        pipeline = IngestPipeline(stages, lock_factory=fake_lock_factory)
        stats = pipeline.run()

        assert stats.skipped is False
        assert stats.ok is True
        assert len(stats.stages) == 1


class TestFormatResumen:
    def test_resumen_corrida_exitosa(self) -> None:
        from femiscraper.ingest import IngestStats, StageResult, format_resumen

        stats = IngestStats(
            stages=[
                StageResult(nombre="scrape", ok=True, intentos=1, duracion_s=312.4,
                            detalle={"guardadas": 42, "duplicadas": 118}),
                StageResult(nombre="classify", ok=True, intentos=1, duracion_s=8.1,
                            detalle={"clasificadas": 42}),
                StageResult(nombre="embed", ok=True, intentos=2, duracion_s=95.0,
                            detalle={"embebidas": 40}),
            ],
            skipped=False,
            duracion_total_s=415.5,
        )

        resumen = format_resumen(stats)

        assert "INGEST RESUMEN" in resumen
        assert "scrape" in resumen and "intentos=1" in resumen
        assert "42 guardadas" in resumen and "118 duplicadas" in resumen
        assert "classify" in resumen and "42 clasificadas" in resumen
        assert "embed" in resumen and "intentos=2" in resumen and "40 embebidas" in resumen
        assert "TOTAL:" in resumen
        assert "ok" in resumen.splitlines()[-1]
        assert "415.5" in resumen

    def test_resumen_fallo_marca_total(self) -> None:
        from femiscraper.ingest import IngestStats, StageResult, format_resumen

        stats = IngestStats(
            stages=[
                StageResult(nombre="scrape", ok=False, intentos=2, duracion_s=5.0, detalle={}),
            ],
            skipped=False,
            duracion_total_s=5.0,
        )

        resumen = format_resumen(stats)

        assert "FALLO" in resumen
        assert resumen.splitlines()[-1].startswith("  TOTAL:")
        assert "FALLO" in resumen.splitlines()[-1]


@pytest.mark.integration
class TestAdvisoryLockIntegration:
    def test_segunda_sesion_no_adquiere_hasta_que_la_primera_libera(self) -> None:
        from sqlalchemy import create_engine

        from femiscraper.config import settings
        from femiscraper.ingest import advisory_lock

        engine = create_engine(settings.DB_URL)
        try:
            with advisory_lock(engine) as acquired_a:
                assert acquired_a is True
                with advisory_lock(engine) as acquired_b:
                    assert acquired_b is False

            with advisory_lock(engine) as acquired_c:
                assert acquired_c is True
        finally:
            engine.dispose()


class TestAvisos:
    def test_la_etapa_puede_devolver_avisos_sin_fallar(self) -> None:
        from femiscraper.ingest import IngestPipeline, format_resumen

        stages = [
            ("scrape", lambda: {"guardadas": 2, "avisos": ["quepasajujuy: el scraper falló (X)", "pregon: sin notas"]}),
            ("classify", lambda: {"clasificadas": 2}),
        ]

        stats = IngestPipeline(stages, sleep=lambda s: None).run()
        resumen = format_resumen(stats)

        assert stats.ok is True
        assert [s.nombre for s in stats.stages] == ["scrape", "classify"]
        assert stats.stages[0].detalle == {"guardadas": 2}
        assert stats.avisos == ["quepasajujuy: el scraper falló (X)", "pregon: sin notas"]
        lineas = resumen.splitlines()
        i = next(n for n, linea in enumerate(lineas) if linea.strip().startswith("scrape:"))
        assert lineas[i + 1].strip() == "AVISO quepasajujuy: el scraper falló (X)"
        assert lineas[i + 2].strip() == "AVISO pregon: sin notas"
        assert "TOTAL: ok con avisos (2)" in lineas[-1]

    def test_sin_avisos_el_total_dice_ok(self) -> None:
        from femiscraper.ingest import IngestPipeline, format_resumen

        stats = IngestPipeline([("scrape", lambda: {"guardadas": 1})], sleep=lambda s: None).run()

        assert stats.avisos == []
        assert "TOTAL: ok  (" in format_resumen(stats).splitlines()[-1]
