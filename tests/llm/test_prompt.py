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

def test_prompt_define_no_aplica():
    """El prompt tiene que ofrecer la categoría de rechazo.

    Sin ella el modelo no tiene dónde poner una noticia ajena a la violencia de
    género y cae a `null` con confianza alta, que el pipeline leía como duda.
    """
    prompt = cargar_prompt()
    assert "no_aplica" in prompt


def test_prompt_enumera_las_cuatro_respuestas_validas():
    prompt = cargar_prompt()
    for valor in ("femicidio", "tentativa", "contexto", "no_aplica"):
        assert f"`{valor}`" in prompt
