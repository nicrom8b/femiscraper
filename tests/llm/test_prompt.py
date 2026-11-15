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


def test_prompt_acota_no_aplica_con_condiciones_explicitas():
    """`no_aplica` tiene que ser la excepción, no el default.

    Regresión medida contra las 73 doradas: con la primera redacción el modelo
    mandó 12 casos legítimos a `no_aplica` (incluido un titular que decía
    "Triple femicidio"), y el F1 macro cayó de 0.908 a 0.821.
    """
    prompt = cargar_prompt()
    # desempate explícito hacia contexto
    assert "elegí SIEMPRE `contexto`" in prompt
    # los términos que vetan un no_aplica
    for termino in ("femicidio", "violencia de género", "abuso sexual", "trata"):
        assert termino in prompt


def test_prompt_incluye_crimenes_de_odio_en_el_alcance():
    """Q1 (resuelta 2026-08-12) definió que los crímenes de odio entran.

    El prompt no los mencionaba y el modelo los rechazaba como `no_aplica`.
    """
    prompt = cargar_prompt()
    assert "odio" in prompt.lower()


def test_prompt_define_la_jurisdiccion_por_el_lugar_del_hecho():
    """Las notas de otras provincias se conservan y se marcan.

    La redacción anterior pedía dejarlas sin marcar («dejalo igual»), lo que
    contradecía el criterio de alcance.
    """
    prompt = cargar_prompt()
    assert "fuera_de_jujuy" in prompt
    assert "lugar del hecho" in prompt
    assert "dejalo igual" not in prompt
    # el campo figura en el ejemplo de salida
    assert '"fuera_de_jujuy": false' in prompt


def test_prompt_de_jurisdiccion_comparte_la_definicion():
    from femiscraper.llm.prompt import cargar_prompt_jurisdiccion

    corto = cargar_prompt_jurisdiccion()
    assert '{"fuera_de_jujuy": true}' in corto
    # la definición es la misma en los dos prompts
    for frase in (
        "ocurrió **fuera de la provincia de Jujuy**",
        "Una mujer jujeña asesinada en Salta → `true`.",
        "que el medio sea jujeño no alcanza para responder `false`",
    ):
        assert frase in corto
        assert frase in cargar_prompt()
