from pathlib import Path

import pytest
import yaml

from femiscraper.rag.eval.eval_set import QueryAnnotation, load_eval_set


def _write_yaml(tmp_path: Path, data: object) -> Path:
    p = tmp_path / "eval.yaml"
    p.write_text(yaml.dump(data, allow_unicode=True))
    return p


def test_carga_basica(tmp_path):
    data = [
        {"id": "q01", "tipo": "geografica", "query": "femicidio en La Quiaca", "relevant_ids": [1, 2]},
        {"id": "q02", "tipo": "temporal", "query": "femicidio en 2024", "relevant_ids": [3]},
    ]
    p = _write_yaml(tmp_path, data)
    result = load_eval_set(p)

    assert len(result) == 2
    assert result[0].id == "q01"
    assert result[0].tipo == "geografica"
    assert result[0].query == "femicidio en La Quiaca"
    assert result[0].relevant_ids == frozenset({1, 2})
    assert isinstance(result[0], QueryAnnotation)


def test_archivo_inexistente_lanza_error():
    with pytest.raises(FileNotFoundError):
        load_eval_set(Path("/tmp/no_existe_jamás.yaml"))


def test_ids_duplicados_lanzan_error(tmp_path):
    data = [
        {"id": "q01", "tipo": "geografica", "query": "query 1", "relevant_ids": []},
        {"id": "q01", "tipo": "temporal", "query": "query 2", "relevant_ids": []},
    ]
    p = _write_yaml(tmp_path, data)
    with pytest.raises(ValueError, match="duplicad"):
        load_eval_set(p)


def test_campos_faltantes_lanzan_error(tmp_path):
    data = [{"id": "q01", "tipo": "geografica", "query": "sin relevant_ids"}]
    p = _write_yaml(tmp_path, data)
    with pytest.raises((KeyError, TypeError, ValueError)):
        load_eval_set(p)
