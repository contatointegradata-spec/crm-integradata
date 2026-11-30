"""Normalização e validação de dados brasileiros: texto para busca, telefone, CNPJ, e-mail.

Tudo aqui é função pura (sem banco), fácil de testar e reaproveitar na importação de
CSV, na captura de leads (Fase 3) e na busca de leads com IA (Fase 4).
"""

import re
import unicodedata

from email_validator import EmailNotValidError, validate_email


def fold(text: str | None) -> str:
    """Minúsculas, sem acentos e com espaços simples: "  José  Ávila" -> "jose avila".

    Gravamos esse texto em `search_text` para a busca ignorar acentos tanto no
    SQLite (testes) quanto no Postgres (onde ainda ganha índice trigram).
    """
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text)
    no_marks = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(no_marks.lower().split())


def digits(text: str | None) -> str:
    return re.sub(r"\D", "", text or "")


# --- Telefone ---------------------------------------------------------------------


def normalize_phone(raw: str, default_country: str = "55") -> str | None:
    """Converte para E.164 (+5534999990000). Devolve None se não parecer um telefone.

    Regras pensadas para o Brasil:
    - "(34) 99999-0000" / "34999990000"   -> +5534999990000 (DDD + número)
    - "034 99999-0000" (zero de operadora) -> idem
    - "+55 34 99999-0000" / "5534999990000" -> idem
    - "+1 415 555 0000"                    -> mantido (internacional com +)
    """
    if not raw:
        return None
    raw = raw.strip()
    has_plus = raw.startswith("+") or raw.startswith("00")
    num = digits(raw)
    if raw.startswith("00"):
        num = num[2:]
    if has_plus:
        return f"+{num}" if 8 <= len(num) <= 15 else None

    num = num.lstrip("0")
    if len(num) in (10, 11):  # DDD + 8 (fixo) ou 9 (celular) dígitos
        return f"+{default_country}{num}"
    if num.startswith(default_country) and len(num) in (12, 13):
        return f"+{num}"
    return None


def is_br_mobile(e164: str) -> bool:
    """Celular brasileiro: +55, DDD de 2 dígitos e número de 9 dígitos começando com 9."""
    return bool(re.fullmatch(r"\+55[1-9]{2}9\d{8}", e164 or ""))


def format_phone(e164: str) -> str:
    """+5534999990000 -> (34) 99999-0000. Outros países ficam como estão."""
    m = re.fullmatch(r"\+55(\d{2})(\d{4,5})(\d{4})", e164 or "")
    return f"({m[1]}) {m[2]}-{m[3]}" if m else e164


# --- CNPJ -------------------------------------------------------------------------
# Desde jul/2026 a Receita emite CNPJ alfanumérico: 12 posições com letras/números
# + 2 dígitos verificadores numéricos. O cálculo é o mesmo módulo 11, usando o valor
# ASCII do caractere menos 48 (assim "0".."9" valem 0..9 e "A" vale 17).

_CNPJ_W1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
_CNPJ_W2 = [6, *_CNPJ_W1]


def _cnpj_dv(base: str, weights: list[int]) -> str:
    total = sum((ord(c) - 48) * w for c, w in zip(base, weights, strict=True))
    rest = total % 11
    return "0" if rest < 2 else str(11 - rest)


def clean_cnpj(raw: str | None) -> str:
    return re.sub(r"[^0-9A-Za-z]", "", raw or "").upper()


def is_valid_cnpj(raw: str | None) -> bool:
    cnpj = clean_cnpj(raw)
    if not re.fullmatch(r"[0-9A-Z]{12}\d{2}", cnpj):
        return False
    if len(set(cnpj)) == 1:  # 00000000000000, 11111111111111...
        return False
    dv1 = _cnpj_dv(cnpj[:12], _CNPJ_W1)
    dv2 = _cnpj_dv(cnpj[:12] + dv1, _CNPJ_W2)
    return cnpj[12:] == dv1 + dv2


def format_cnpj(cnpj: str) -> str:
    c = clean_cnpj(cnpj)
    if len(c) != 14:
        return cnpj
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}"


# --- E-mail -----------------------------------------------------------------------


def normalize_email_address(raw: str) -> str | None:
    """Valida o formato (sem consultar DNS) e devolve em minúsculas; None se inválido."""
    try:
        info = validate_email(raw.strip(), check_deliverability=False)
    except EmailNotValidError:
        return None
    return info.normalized.lower()


# --- Outros -----------------------------------------------------------------------

UF_LIST = frozenset(
    "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()  # noqa: SIM905
)


def normalize_url(raw: str | None) -> str | None:
    """Aceita "integradata.com.br" e completa com https://."""
    if not raw or not raw.strip():
        return None
    url = raw.strip()
    if not re.match(r"^https?://", url, re.IGNORECASE):
        url = f"https://{url}"
    return url


def normalize_instagram(raw: str | None) -> str | None:
    """ "https://instagram.com/integradata/" ou "@integradata" -> "integradata"."""
    if not raw or not raw.strip():
        return None
    value = raw.strip()
    m = re.search(r"instagram\.com/([A-Za-z0-9._]+)", value)
    handle = m[1] if m else value.lstrip("@")
    handle = handle.strip("/ ")
    return handle or None
