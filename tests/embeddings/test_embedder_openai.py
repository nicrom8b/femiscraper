from unittest.mock import MagicMock, patch

import pytest

openai = pytest.importorskip("openai")  # noqa: E402
from pydantic import SecretStr  # noqa: E402


def make_openai_response(embeddings: list[list[float]]):
    response = MagicMock()
    response.data = [MagicMock(embedding=e) for e in embeddings]
    return response


@pytest.fixture
def openai_client():
    return MagicMock()


@pytest.fixture
def openai_embedder(openai_client):
    with patch("openai.OpenAI", return_value=openai_client):
        from femiscraper.embeddings.openai import OpenAIEmbedder

        return OpenAIEmbedder(api_key=SecretStr("test-key")), openai_client


def test_openai_pasa_dimensions_al_cliente(openai_embedder):
    embedder, client = openai_embedder
    client.embeddings.create.return_value = make_openai_response([[0.1] * 1536])

    embedder.embed_documents(["x"])

    _, kwargs = client.embeddings.create.call_args
    assert kwargs["dimensions"] == 1536


def test_openai_dim_matryoshka_truncado():
    client = MagicMock()
    with patch("openai.OpenAI", return_value=client):
        from femiscraper.embeddings.openai import OpenAIEmbedder

        embedder = OpenAIEmbedder(dim=512, api_key=SecretStr("test-key"))
        client.embeddings.create.return_value = make_openai_response([[0.1] * 512])

        result = embedder.embed_documents(["x"])

        _, kwargs = client.embeddings.create.call_args
        assert kwargs["dimensions"] == 512
        assert len(result[0]) == 512


def test_openai_embed_documents_y_embed_query_mismo_flujo(openai_embedder):
    embedder, client = openai_embedder

    vec = [0.1] * 1536
    client.embeddings.create.return_value = make_openai_response([vec])

    embedder.embed_documents(["x"])
    call_docs = client.embeddings.create.call_args

    client.embeddings.create.reset_mock()
    client.embeddings.create.return_value = make_openai_response([vec])

    embedder.embed_query("x")
    call_query = client.embeddings.create.call_args

    assert call_docs[1]["model"] == call_query[1]["model"]
    assert call_docs[1]["dimensions"] == call_query[1]["dimensions"]


def test_openai_retry_on_rate_limit(openai_embedder, monkeypatch):
    embedder, client = openai_embedder

    sleep_calls = []
    monkeypatch.setattr("femiscraper.embeddings.openai.time.sleep", lambda s: sleep_calls.append(s))

    import httpx

    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 429
    mock_response.headers = {}
    rate_limit = openai.RateLimitError("rate limited", response=mock_response, body=None)
    success = make_openai_response([[0.5] * 1536])

    client.embeddings.create.side_effect = [rate_limit, success]

    result = embedder.embed_documents(["a"])

    assert len(result[0]) == 1536
    assert sleep_calls == [1]


def test_openai_constructor_sin_api_key_falla(monkeypatch):
    import femiscraper.config as cfg

    monkeypatch.setattr(cfg.settings, "OPENAI_API_KEY", None)

    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        with patch("openai.OpenAI"):
            from femiscraper.embeddings.openai import OpenAIEmbedder

            OpenAIEmbedder()
