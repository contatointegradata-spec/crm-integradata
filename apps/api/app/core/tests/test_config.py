import pytest
from pydantic import ValidationError

from app.core.config import DEV_SECRET_KEY, Settings


@pytest.mark.parametrize(
    "key", [DEV_SECRET_KEY, "curta", "troque-esta-chave-por-uma-aleatoria-com-48-caracteres"]
)
def test_production_rejects_weak_secret(key: str) -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="production", secret_key=key)


def test_production_accepts_strong_secret() -> None:
    s = Settings(app_env="production", secret_key="x" * 48, cookie_secure=None)
    assert s.secure_cookies is True


def test_cors_origins_parsing() -> None:
    s = Settings(cors_origins="https://a.com, https://b.com ,")
    assert s.cors_origin_list == ["https://a.com", "https://b.com"]
