from femiscraper.config import Settings


def test_variable_fragmentos_activos_vieja_no_rompe_el_arranque(monkeypatch):
    """El `.env` del servidor puede seguir trayendo FRAGMENTOS_ACTIVOS: se ignora."""
    monkeypatch.setenv("FRAGMENTOS_ACTIVOS", "true")

    s = Settings()

    assert not hasattr(s, "FRAGMENTOS_ACTIVOS")
