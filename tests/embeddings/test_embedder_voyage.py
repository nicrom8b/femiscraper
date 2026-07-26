from unittest.mock import MagicMock, patch

import pytest

voyageai = pytest.importorskip("voyageai")  # noqa: E402
from pydantic import SecretStr  # noqa: E402


def make_voyage_result(embeddings):
    result = MagicMock()
    result.embeddings = embeddings
    return result


@pytest.fixture
def voyage_client():
    return MagicMock()


@pytest.fixture
def voyage_embedder(voyage_client):
    with patch("voyageai.Client", return_value=voyage_client):
        from femiscraper.embeddings.voyage import VoyageEmbedder

        return VoyageEmbedder(api_key=SecretStr("test-key")), voyage_client


def test_voyage_embed_documents_pasa_input_type_document(voyage_embedder):
    embedder, client = voyage_embedder
    client.embed.return_value = make_voyage_result([[0.1, 0.2]])

    embedder.embed_documents(["texto"])

    client.embed.assert_called_once()
    _, kwargs = client.embed.call_args
    assert kwargs["input_type"] == "document"


def test_voyage_embed_query_pasa_input_type_query(voyage_embedder):
    embedder, client = voyage_embedder
    client.embed.return_value = make_voyage_result([[0.1, 0.2]])

    embedder.embed_query("query")

    client.embed.assert_called_once()
    _, kwargs = client.embed.call_args
    assert kwargs["input_type"] == "query"


def test_voyage_retry_on_rate_limit_dos_fallos_luego_exito(voyage_embedder, monkeypatch):
    embedder, client = voyage_embedder

    sleep_calls = []
    monkeypatch.setattr("femiscraper.embeddings.voyage.time.sleep", lambda s: sleep_calls.append(s))

    rate_limit = voyageai.error.RateLimitError("rate limit")
    success = make_voyage_result([[0.5] * 1024])
    client.embed.side_effect = [rate_limit, rate_limit, success]

    result = embedder.embed_documents(["a"])

    assert result == [[0.5] * 1024]
    assert sleep_calls == [1, 4]


def test_voyage_rate_limit_persistente_propaga(voyage_embedder, monkeypatch):
    embedder, client = voyage_embedder

    monkeypatch.setattr("femiscraper.embeddings.voyage.time.sleep", lambda s: None)

    rate_limit = voyageai.error.RateLimitError("rate limit")
    client.embed.side_effect = rate_limit

    with pytest.raises(voyageai.error.RateLimitError):
        embedder.embed_documents(["a"])


def test_voyage_constructor_sin_api_key_falla(monkeypatch):
    import femiscraper.config as cfg

    monkeypatch.setattr(cfg.settings, "VOYAGE_API_KEY", None)

    with pytest.raises(ValueError, match="VOYAGE_API_KEY"):
        with patch("voyageai.Client"):
            from femiscraper.embeddings.voyage import VoyageEmbedder

            VoyageEmbedder()
