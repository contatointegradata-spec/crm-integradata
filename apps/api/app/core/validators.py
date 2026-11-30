"""Tipos Pydantic reutilizáveis com validação/normalização brasileira.

Uso:  `phone: PhoneBR | None = None` — o valor chega como "(34) 99999-0000" e é
gravado como "+5534999990000". Mensagens de erro em pt-BR (aparecem no `details`).
"""

from collections.abc import Callable
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, StringConstraints

from app.core import text


def _strip_or_none(value: object) -> object:
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def _phone(value: str) -> str:
    e164 = text.normalize_phone(value)
    if not e164:
        raise ValueError("Telefone inválido. Use DDD + número, ex.: (34) 99999-0000.")
    return e164


def _cnpj(value: str) -> str:
    if not text.is_valid_cnpj(value):
        raise ValueError("CNPJ inválido.")
    return text.clean_cnpj(value)


def _uf(value: str) -> str:
    uf = value.upper()
    if uf not in text.UF_LIST:
        raise ValueError("UF inválida.")
    return uf


def _email(value: str) -> str:
    email = text.normalize_email_address(value)
    if not email:
        raise ValueError("E-mail inválido.")
    return email


def _url(value: str) -> str:
    url = text.normalize_url(value)
    if not url or " " in url or "." not in url:
        raise ValueError("Endereço (URL) inválido.")
    return url[:300]


def _instagram(value: str) -> str:
    handle = text.normalize_instagram(value)
    if not handle:
        raise ValueError("Instagram inválido.")
    return handle[:100]


def _cep(value: str) -> str:
    d = text.digits(value)
    if len(d) != 8:
        raise ValueError("CEP inválido.")
    return f"{d[:5]}-{d[5:]}"


def _opt(fn: Callable[[str], str]) -> Callable[[str | None], str | None]:
    """Deixa None passar: vazio ("" ou só espaços) significa "sem valor"."""

    def inner(value: str | None) -> str | None:
        return fn(value) if value is not None else None

    return inner


Clean = BeforeValidator(_strip_or_none)

# Todos aceitam None / "" (vira None). Para obrigatório, combine com o campo sem default.
OptStr = Annotated[str | None, Clean]
PhoneBR = Annotated[str | None, Clean, AfterValidator(_opt(_phone))]
CNPJ = Annotated[str | None, Clean, AfterValidator(_opt(_cnpj))]
UF = Annotated[str | None, Clean, AfterValidator(_opt(_uf))]
Email = Annotated[str | None, Clean, AfterValidator(_opt(_email))]
Url = Annotated[str | None, Clean, AfterValidator(_opt(_url))]
Instagram = Annotated[str | None, Clean, AfterValidator(_opt(_instagram))]
CEP = Annotated[str | None, Clean, AfterValidator(_opt(_cep))]
# Nome obrigatório: sem espaços nas pontas e não vazio.
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
