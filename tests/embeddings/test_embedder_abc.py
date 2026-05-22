from unittest.mock import patch

from tests.embeddings.conftest import FakeEmbedder


def test_embed_documents_empty_returns_empty():
    fake = FakeEmbedder()
    assert fake.embed_documents([]) == []


def test_embed_documents_no_invoca_modelo_en_empty():
    fake = FakeEmbedder()
    with patch.object(fake, "_encode_documents") as mock_encode:
        result = fake.embed_documents([])
    assert result == []
    mock_encode.assert_not_called()


def test_embed_query_retorna_lista_de_floats_no_anidada():
    fake = FakeEmbedder(dim=768)
    result = fake.embed_query("test query")
    assert isinstance(result, list)
    assert len(result) == 768
    assert all(isinstance(v, float) for v in result)
