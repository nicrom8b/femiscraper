from tests.embeddings.conftest import FakeEmbedder


def test_fake_embedder_determinismo():
    fake = FakeEmbedder()
    v1 = fake.embed_documents(["hola", "mundo"])
    v2 = fake.embed_documents(["hola", "mundo"])
    assert v1 == v2


def test_fake_embedder_dim_respetada():
    fake = FakeEmbedder(dim=384)
    vec = fake.embed_query("x")
    assert len(vec) == 384


def test_fake_embedder_textos_distintos_vectores_distintos():
    fake = FakeEmbedder()
    result = fake.embed_documents(["a", "b"])
    assert result[0] != result[1]


def test_fake_embedder_empty_list():
    fake = FakeEmbedder()
    assert fake.embed_documents([]) == []
