import pytest

from femiscraper.llm.prompt import cargar_prompt


def test_cargar_prompt_lee_el_archivo():
    prompt = cargar_prompt()
    assert "tipo_caso" in prompt
    assert "confianza" in prompt
    assert len(prompt) > 500


def test_cargar_prompt_falla_si_no_existe(monkeypatch, tmp_path):
    import femiscraper.llm.prompt as prompt_mod

    inexistente = tmp_path / "no-existe.md"
    monkeypatch.setattr(prompt_mod, "_PROMPT_PATH", inexistente)
    with pytest.raises(FileNotFoundError):
        prompt_mod.cargar_prompt()