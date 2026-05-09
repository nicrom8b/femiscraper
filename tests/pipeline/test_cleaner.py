from femiscraper.pipeline.cleaner import clean_text


def test_elimina_tags_html():
    assert clean_text("<p>Texto con <b>HTML</b></p>") == "Texto con HTML"


def test_decodifica_entidades():
    assert "\"" in clean_text("&quot;palabra&quot;")
    assert "&" in clean_text("uno &amp; dos")
    assert "'" in clean_text("&#x27;comilla&#x27;")


def test_normaliza_espacios():
    result = clean_text("texto   con    espacios")
    assert "  " not in result


def test_texto_plano_sin_cambio_significativo():
    text = "Texto sin HTML"
    assert clean_text(text) == text


def test_nbsp_eliminado():
    result = clean_text("texto&nbsp;con&nbsp;nbsp")
    assert "&nbsp;" not in result


def test_retorna_strip():
    assert clean_text("  hola  ") == "hola"
