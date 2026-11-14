from types import SimpleNamespace

import pytest

from femiscraper.embeddings.fragmentos import (
    MAX_TOKENS_TITULO,
    TokenizadorPalabras,
    fragmentar,
    texto_de_fragmento,
    texto_para_indexar,
)

TOK = TokenizadorPalabras()

PIE_TODOJUJUY = (
    "Recibí las noticias en tu celular sumándote alCanal de WhatsApp deTodoJujuy.com. "
    "Ingresá al siguiente enlace:https://whatsapp.com/channel/0029VaQ05Jk6BIErMlCL0v0j\n\n"
    "Si querés, podés activar las notificaciones.\n\n"
    "Además, podés comunicarte con nosotros a través delWhatsApp de las Noticias al3885007777."
)


def _nota(fuente: str, contenido: str) -> SimpleNamespace:
    return SimpleNamespace(fuente=fuente, contenido=contenido, titulo="Título")


def _palabras(n: int) -> str:
    return " ".join(f"p{i}" for i in range(n))


# --- texto_para_indexar -----------------------------------------------------

def test_quita_pie_de_whatsapp_de_todojujuy():
    cuerpo = "Un hombre quedó detenido en el marco de la investigación por el incendio."
    nota = _nota("todojujuy", f"{cuerpo}\n\n{PIE_TODOJUJUY}")

    texto = texto_para_indexar(nota)

    assert "Canal de WhatsApp" not in texto
    assert "3885007777" not in texto
    assert texto == cuerpo


def test_regla_de_todojujuy_no_se_aplica_a_otra_fuente():
    contenido = (
        "La fiscalía difundió el parte por su Canal de WhatsApp oficial durante la mañana. "
        "Recibí las noticias en tu celular sumándote al Canal de WhatsApp del medio y seguí leyendo."
    )

    assert texto_para_indexar(_nota("pregon", contenido)) == contenido


def test_quita_temas_relacionados_de_somosjujuy_y_conserva_lo_que_sigue():
    contenido = (
        "Quedará a disposición del juzgado que investiga el caso."
        "Temas relacionadosFemicidio Florencio VarelaFlorencio VarelaPequeño J\n\n"
        "Por el caso ya hay once imputados con distintos grados de participación."
    )

    texto = texto_para_indexar(_nota("somosjujuy", contenido))

    assert "Temas relacionados" not in texto
    assert "Pequeño J" not in texto
    assert texto.startswith("Quedará a disposición del juzgado que investiga el caso.")
    assert texto.endswith("Por el caso ya hay once imputados con distintos grados de participación.")


def test_quita_oraciones_repetidas_y_conserva_la_primera():
    repetida = (
        "La investigación fue realizada por la Fiscalía Especializada en Violencia de Género."
    )
    contenido = f"Primera parte del texto. {repetida} Parte del medio. {repetida}\n\n{repetida} Cierre."

    texto = texto_para_indexar(_nota("somosjujuy", contenido))

    assert texto.count(repetida) == 1
    assert texto.index(repetida) < texto.index("Parte del medio.")
    assert texto.endswith("Cierre.")


def test_quita_repetidas_pegadas_sin_espacio():
    repetida = "Sus cuerpos fueron enterrados en el mismo lugar."
    contenido = f"Fueron asesinadas en Florencio Varela. {repetida}{repetida}{repetida}"

    assert texto_para_indexar(_nota("somosjujuy", contenido)).count(repetida) == 1


def test_oraciones_cortas_repetidas_se_conservan():
    contenido = "Lo negó ante el juez. Sin embargo, no fue así. Insistió luego. Sin embargo, no fue así."

    assert texto_para_indexar(_nota("eltribuno", contenido)) == contenido


def test_no_modifica_la_nota():
    contenido = f"Texto de la nota.\n\n{PIE_TODOJUJUY}"
    nota = _nota("todojujuy", contenido)

    texto_para_indexar(nota)

    assert nota.contenido == contenido


def test_contenido_nulo_devuelve_vacio():
    assert texto_para_indexar(_nota("pregon", None)) == ""


# --- fragmentar -------------------------------------------------------------

def test_texto_corto_produce_un_fragmento_igual_al_texto():
    texto = _palabras(300)

    assert fragmentar(texto, TOK, ventana=440, paso=360) == [texto]


def test_texto_justo_en_la_ventana_produce_un_fragmento():
    assert len(fragmentar(_palabras(440), TOK, ventana=440, paso=360)) == 1


def test_texto_largo_se_cubre_completo():
    texto = _palabras(1000)

    frags = fragmentar(texto, TOK, ventana=440, paso=360)

    assert len(frags) == 3
    cubiertas = {p for f in frags for p in f.split()}
    assert cubiertas == set(texto.split())
    assert frags[0].split()[0] == "p0"
    assert frags[-1].split()[-1] == "p999"
    # el último llega al final y aporta más tokens nuevos que el solapamiento
    assert frags[-1].split()[0] == "p720"


@pytest.mark.parametrize("n", [441, 800, 801, 1160, 1161, 5000, 68_000])
def test_ningun_fragmento_supera_la_ventana_y_no_se_pierde_nada(n):
    texto = _palabras(n)

    frags = fragmentar(texto, TOK, ventana=440, paso=360)

    assert all(len(f.split()) <= 440 for f in frags)
    assert {p for f in frags for p in f.split()} == set(texto.split())


def test_fragmentos_consecutivos_se_solapan():
    frags = fragmentar(_palabras(2000), TOK, ventana=440, paso=360)

    for a, b in zip(frags, frags[1:]):
        assert set(a.split()) & set(b.split())


def test_por_defecto_la_ventana_avanza_de_a_media_ventana():
    frags = fragmentar(_palabras(1000), TOK)

    assert [f.split()[0] for f in frags] == ["p0", "p220", "p440", "p660"]
    assert frags[-1].split()[-1] == "p999"


@pytest.mark.parametrize("n", [441, 661, 1000, 5000])
def test_el_ultimo_fragmento_no_es_redundante(n):
    frags = fragmentar(_palabras(n), TOK)

    nuevas = set(frags[-1].split()) - set(frags[-2].split())
    assert nuevas


@pytest.mark.parametrize("texto", ["", "   ", "\n\n"])
def test_texto_vacio_no_produce_fragmentos(texto):
    assert fragmentar(texto, TOK) == []


def test_paso_invalido_falla():
    with pytest.raises(ValueError):
        fragmentar("hola", TOK, ventana=10, paso=11)


# --- texto_de_fragmento -----------------------------------------------------

def test_antepone_el_titulo():
    assert texto_de_fragmento("Condenaron al acusado", "El tribunal...", TOK) == (
        "Condenaron al acusado. El tribunal..."
    )


def test_titulo_largo_se_limita():
    titulo = " ".join(f"t{i}" for i in range(90))

    texto = texto_de_fragmento(titulo, "cuerpo", TOK)

    assert texto.endswith(". cuerpo")
    assert len(texto.split(". ")[0].split()) == MAX_TOKENS_TITULO


@pytest.mark.parametrize("titulo", [None, "", "   "])
def test_sin_titulo_devuelve_el_fragmento(titulo):
    assert texto_de_fragmento(titulo, "cuerpo", TOK) == "cuerpo"


# --- con el tokenizador real de e5 (lento) -----------------------------------

@pytest.mark.slow
def test_e5_ningun_fragmento_se_trunca():
    from pathlib import Path

    from femiscraper.embeddings.local import LocalEmbedder

    modelo = "/tmp/multilingual-e5-base"
    if not Path(modelo).is_dir():
        pytest.skip("requiere ./scripts/setup_e5_model.sh")
    embedder = LocalEmbedder(modelo, dim=768, passage_prefix="passage: ", device="cpu")
    tok = embedder.tokenizador
    oracion = "La víctima, de 34 años, había denunciado a su ex pareja en la comisaría de Palpalá. "
    texto = " ".join(f"{oracion}Hecho {i}." for i in range(250))
    titulo = "Condenaron a prisión perpetua al acusado por el femicidio ocurrido en Palpalá " * 4

    assert len(tok.codificar(texto)) > 5000
    frags = fragmentar(texto, tok)

    maximo = embedder._model.max_seq_length
    for f in frags:
        enviado = "passage: " + texto_de_fragmento(titulo, f, tok)
        assert len(embedder._model.tokenizer(enviado)["input_ids"]) <= maximo
    # nada se pierde: cada «Hecho i.» aparece en algún fragmento
    junto = " ".join(frags)
    assert all(f"Hecho {i}." in junto for i in range(250))


@pytest.mark.slow
def test_e5_tokenizador_ida_y_vuelta():
    from pathlib import Path

    from femiscraper.embeddings.local import LocalEmbedder

    modelo = "/tmp/multilingual-e5-base"
    if not Path(modelo).is_dir():
        pytest.skip("requiere ./scripts/setup_e5_model.sh")
    tok = LocalEmbedder(modelo, dim=768, device="cpu").tokenizador
    texto = "La víctima tenía 34 años."

    assert tok.decodificar(tok.codificar(texto)).split() == texto.split()
    assert len(tok.codificar(texto)) == len(
        tok._tokenizer(texto, add_special_tokens=False)["input_ids"]
    )
