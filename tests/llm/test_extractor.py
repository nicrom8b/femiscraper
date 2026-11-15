import pytest

from femiscraper.llm.extractor import ExtractorError, ExtractorLLM


class _RespuestaFalsa:
    class _Choice:
        class_message_content = ""

        def __init__(self, content):
            self.message = type("_Msg", (), {"content": content})()

    def __init__(self, content):
        self.choices = [self._Choice(content)]


@pytest.fixture
def extractor(monkeypatch):
    """Extractor con key provista explícitamente; el proveedor se mockea por test."""
    return ExtractorLLM(api_key="sk-test")


@pytest.fixture(autouse=True)
def sin_key(monkeypatch):
    """Quita la key global para que el caso sin key sea reproducible."""
    monkeypatch.delenv("OPENCODE_GO_API_KEY", raising=False)
    import femiscraper.llm.extractor as mod

    monkeypatch.setattr(mod.settings, "OPENCODE_GO_API_KEY", None)
    yield


def test_extractor_sin_key_falla_con_mensaje_accionable(monkeypatch):
    class _SettingsSinKey:
        OPENCODE_GO_API_KEY = None
        LLM_MODEL = "x"
        LLM_BASE_URL = "http://x"
        LLM_UMBRAL_CONFIANZA = 0.0

    monkeypatch.setattr("femiscraper.llm.extractor.settings", _SettingsSinKey())
    with pytest.raises(ExtractorError, match="OPENCODE_GO_API_KEY"):
        ExtractorLLM()


def test_extraer_parsea_json_femicidio(extractor, monkeypatch):
    def fake_completion(**kwargs):
        return _RespuestaFalsa('{"tipo_caso": "femicidio", "confianza": 0.95, '
                               '"victima": "María García", "victima_edad": 42, '
                               '"agresor": "Juan Pérez", "vinculo": "ex_pareja"}')

    monkeypatch.setattr("litellm.completion", fake_completion)
    r = extractor.extraer("Femicidio en Jujuy", "una mujer fue asesinada")
    assert r.tipo_caso == "femicidio"
    assert r.victima == "María García"
    assert r.agresor == "Juan Pérez"
    assert r.vinculo == "ex_pareja"


def test_extraer_contexto_no_exige_ufem(extractor, monkeypatch):
    def fake_completion(**kwargs):
        return _RespuestaFalsa('{"tipo_caso": "contexto", "confianza": 0.9}')

    monkeypatch.setattr("litellm.completion", fake_completion)
    r = extractor.extraer("Marcha Ni Una Menos", "la marcha convocó...")
    assert r.tipo_caso == "contexto"
    assert r.victima is None
    assert r.agresor is None


def test_respuesta_no_json_levanta_extractor_error(extractor, monkeypatch):
    def fake_completion(**kwargs):
        return _RespuestaFalsa("esto no es json")

    monkeypatch.setattr("litellm.completion", fake_completion)
    with pytest.raises(ExtractorError, match="JSON"):
        extractor.extraer("Título", "contenido")


def test_salida_fuera_de_schema_levanta_extractor_error(extractor, monkeypatch):
    def fake_completion(**kwargs):
        return _RespuestaFalsa('{"tipo_caso": "nada", "confianza": 0.9}')

    monkeypatch.setattr("litellm.completion", fake_completion)
    with pytest.raises(ExtractorError, match="schema|confianza|tipo_caso"):
        extractor.extraer("Título", "contenido")


def test_abstencion_por_umbral(extractor, monkeypatch):
    def fake_completion(**kwargs):
        return _RespuestaFalsa('{"tipo_caso": "femicidio", "confianza": 0.5, '
                               '"victima": "María"}')

    monkeypatch.setattr("litellm.completion", fake_completion)
    extractor._umbral = 0.7
    r = extractor.extraer("Título", "contenido")
    assert r.tipo_caso is None
    assert r.requiere_revision is True


def test_extraer_batch_no_aborta_en_error(extractor, monkeypatch):
    respuestas = [
        '{"tipo_caso": "femicidio", "confianza": 0.9}',
        "no json",
        '{"tipo_caso": "contexto", "confianza": 0.8}',
    ]

    def fake_completion(**kwargs):
        return _RespuestaFalsa(respuestas.pop(0))

    monkeypatch.setattr("litellm.completion", fake_completion)
    resultados = extractor.extraer_batch([
        (1, "t1", "c1"),
        (2, "t2", "c2"),
        (3, "t3", "c3"),
    ])
    assert resultados[0][1].tipo_caso == "femicidio"
    assert resultados[1][1] is None
    assert resultados[1][2] is not None
    assert resultados[2][1].tipo_caso == "contexto"

def test_umbral_por_defecto_permite_abstencion_real(extractor, monkeypatch):
    """Con el umbral por defecto, una confianza baja tiene que abstenerse.

    Regresión: con `LLM_UMBRAL_CONFIANZA = 0.0` la condición `confianza < umbral`
    era inalcanzable y la abstención por duda nunca se disparaba en producción.
    """
    def fake_completion(**kwargs):
        return _RespuestaFalsa('{"tipo_caso": "femicidio", "confianza": 0.3}')

    monkeypatch.setattr("litellm.completion", fake_completion)
    r = extractor.extraer("Titulo dudoso", "contenido ambiguo")
    assert r.tipo_caso is None
    assert r.requiere_revision is True


def test_no_aplica_no_se_convierte_en_abstencion(extractor, monkeypatch):
    """Un rechazo con confianza alta se conserva como `no_aplica`."""
    def fake_completion(**kwargs):
        return _RespuestaFalsa('{"tipo_caso": "no_aplica", "confianza": 0.95}')

    monkeypatch.setattr("litellm.completion", fake_completion)
    r = extractor.extraer("Amenazas a un politico", "nada que ver con VG")
    assert r.tipo_caso == "no_aplica"
    assert r.requiere_revision is False


def test_respuesta_truncada_por_tope_de_tokens_falla_con_mensaje_claro(
    extractor, monkeypatch
):
    """DeepSeek V4 gasta tokens razonando: si se agota el tope, el JSON no cierra.

    El error tiene que decir que fue truncamiento, no "JSON inválido", para no
    mandar a depurar el prompt cuando el problema es `LLM_MAX_TOKENS`.
    """

    class _RespuestaTruncada(_RespuestaFalsa):
        class _Choice(_RespuestaFalsa._Choice):
            finish_reason = "length"

    def fake_completion(**kwargs):
        return _RespuestaTruncada("")

    monkeypatch.setattr("litellm.completion", fake_completion)
    with pytest.raises(ExtractorError, match="LLM_MAX_TOKENS"):
        extractor.extraer("Titulo", "contenido")


def test_la_llamada_al_llm_lleva_timeout(extractor, monkeypatch):
    """Sin timeout, un cuelgue del proveedor deja el lote esperando para siempre.

    Es el riesgo real del `ingest` desatendido (06:00/13:00) y de las corridas
    de produccion largas.
    """
    capturado = {}

    def fake_completion(**kwargs):
        capturado.update(kwargs)
        return _RespuestaFalsa('{"tipo_caso": "contexto", "confianza": 0.9}')

    monkeypatch.setattr("litellm.completion", fake_completion)
    extractor.extraer("Titulo", "contenido")

    assert capturado.get("timeout") is not None
    assert capturado["timeout"] > 0
    # reintentos del proveedor ante fallo transitorio
    assert capturado.get("num_retries", 0) >= 1


def test_extraer_lee_fuera_de_jujuy(extractor, monkeypatch):
    def fake_completion(**kwargs):
        return _RespuestaFalsa(
            '{"tipo_caso": "femicidio", "confianza": 0.9, "fuera_de_jujuy": true}'
        )

    monkeypatch.setattr("litellm.completion", fake_completion)
    r = extractor.extraer("Femicidio en Chaco", "ocurrió en Resistencia")
    assert r.fuera_de_jujuy is True


def test_extraer_sin_fuera_de_jujuy_queda_en_none(extractor, monkeypatch):
    def fake_completion(**kwargs):
        return _RespuestaFalsa('{"tipo_caso": "contexto", "confianza": 0.9}')

    monkeypatch.setattr("litellm.completion", fake_completion)
    assert extractor.extraer("Marcha", "texto").fuera_de_jujuy is None


@pytest.mark.parametrize(
    "respuesta, esperado",
    [
        ('{"fuera_de_jujuy": true}', True),
        ('{"fuera_de_jujuy": false}', False),
        ('{"fuera_de_jujuy": null}', None),
        ('```json\n{"fuera_de_jujuy": true}\n```', True),
    ],
)
def test_ubicar_devuelve_los_tres_estados(extractor, monkeypatch, respuesta, esperado):
    visto = {}

    def fake_completion(**kwargs):
        visto["system"] = kwargs["messages"][0]["content"]
        return _RespuestaFalsa(respuesta)

    monkeypatch.setattr("litellm.completion", fake_completion)
    assert extractor.ubicar("Título", "Contenido") is esperado
    # usa el prompt corto, no el de la capa 2
    assert "Prompt de jurisdicción" in visto["system"]


@pytest.mark.parametrize(
    "respuesta", ['{"otra_cosa": 1}', '{"fuera_de_jujuy": "si"}', "no es json"]
)
def test_ubicar_rechaza_respuestas_fuera_de_schema(extractor, monkeypatch, respuesta):
    monkeypatch.setattr("litellm.completion", lambda **kw: _RespuestaFalsa(respuesta))
    with pytest.raises(ExtractorError):
        extractor.ubicar("Título", "Contenido")
