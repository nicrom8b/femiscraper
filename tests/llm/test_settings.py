from femiscraper.config import settings


def test_model_default_deepseek_v4_flash():
    assert settings.LLM_MODEL == "openai/deepseek-v4-flash"


def test_base_url_opencode_go():
    assert settings.LLM_BASE_URL == "https://opencode.ai/zen/go/v1"


def test_settings_no_exponen_secret_en_str():
    # El valor de la key nunca debe verse al hacer str(settings)
    assert "sk-" not in str(settings)