import pytest

from app.core import text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("(34) 99999-0000", "+5534999990000"),
        ("34 3821-0000", "+553438210000"),
        ("034 99999-0000", "+5534999990000"),
        ("+55 34 99999-0000", "+5534999990000"),
        ("5534999990000", "+5534999990000"),
        ("0055 34 99999 0000", "+5534999990000"),
        ("+1 415 555 0000", "+14155550000"),
        ("12345", None),
        ("", None),
    ],
)
def test_normalize_phone(raw: str, expected: str | None) -> None:
    assert text.normalize_phone(raw) == expected


def test_mobile_and_format() -> None:
    assert text.is_br_mobile("+5534999990000")
    assert not text.is_br_mobile("+553438210000")
    assert text.format_phone("+5534999990000") == "(34) 99999-0000"


@pytest.mark.parametrize(
    ("raw", "valid"),
    [
        ("11.222.333/0001-81", True),
        ("11222333000181", True),
        ("11.222.333/0001-82", False),
        ("00000000000000", False),
        ("123", False),
        # CNPJ alfanumérico (Receita, jul/2026) — exemplo oficial da Receita Federal
        ("12.ABC.345/01DE-35", True),
        ("12.ABC.345/01DE-36", False),
    ],
)
def test_cnpj(raw: str, valid: bool) -> None:
    assert text.is_valid_cnpj(raw) is valid


def test_fold_and_misc() -> None:
    assert text.fold("  José   ÁVILA ") == "jose avila"
    assert text.normalize_instagram("https://www.instagram.com/integradata/") == "integradata"
    assert text.normalize_instagram("@integradata") == "integradata"
    assert text.normalize_url("integradata.com.br") == "https://integradata.com.br"
    assert text.normalize_email_address("Ana@Exemplo.COM") == "ana@exemplo.com"
    assert text.normalize_email_address("nao-e-email") is None
