from unittest.mock import MagicMock, patch

import numpy as np
import pytest


@pytest.fixture
def mock_model():
    model = MagicMock()
    model.encode.return_value = np.array([[0.1] * 768])
    return model


@patch("femiscraper.embeddings.local.SentenceTransformer")
def test_local_embedder_sin_prefijos_no_modifica_texto(mock_st):
    mock_instance = MagicMock()
    mock_instance.encode.return_value = np.array([[0.1] * 768])
    mock_st.return_value = mock_instance

    from femiscraper.embeddings.local import LocalEmbedder

    embedder = LocalEmbedder("some-model", dim=768)
    embedder.embed_documents(["hola"])

    mock_instance.encode.assert_called_once_with(["hola"], convert_to_numpy=True)


@patch("femiscraper.embeddings.local.SentenceTransformer")
def test_local_embedder_aplica_prefijo_passage_e5(mock_st):
    mock_instance = MagicMock()
    mock_instance.encode.return_value = np.array([[0.1] * 768])
    mock_st.return_value = mock_instance

    from femiscraper.embeddings.local import LocalEmbedder

    embedder = LocalEmbedder("intfloat/multilingual-e5-base", dim=768, passage_prefix="passage: ")
    embedder.embed_documents(["hola"])

    mock_instance.encode.assert_called_once_with(["passage: hola"], convert_to_numpy=True)


@patch("femiscraper.embeddings.local.SentenceTransformer")
def test_local_embedder_aplica_prefijo_query_e5(mock_st):
    mock_instance = MagicMock()
    mock_instance.encode.return_value = np.array([[0.1] * 768])
    mock_st.return_value = mock_instance

    from femiscraper.embeddings.local import LocalEmbedder

    embedder = LocalEmbedder("intfloat/multilingual-e5-base", dim=768, query_prefix="query: ")
    embedder.embed_query("hola")

    mock_instance.encode.assert_called_once_with(["query: hola"], convert_to_numpy=True)


@pytest.mark.slow
def test_local_embedder_dim_correcta_mpnet():
    from femiscraper.embeddings.local import LocalEmbedder

    try:
        embedder = LocalEmbedder(
            "sentence-transformers/paraphrase-multilingual-mpnet-base-v2", dim=768
        )
    except Exception as exc:
        pytest.skip(f"No se pudo descargar el modelo (red/proxy): {exc}")

    vectors = embedder.embed_documents(["test"])
    assert len(vectors) == 1
    assert len(vectors[0]) == 768
