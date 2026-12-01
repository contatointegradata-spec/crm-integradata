"""Valor por extenso em português (contratos).

1500.5 -> "mil e quinhentos reais e cinquenta centavos"
"""

from decimal import Decimal

from app.core.money import q

_UNITS = [
    "zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez",
    "onze", "doze", "treze", "quatorze", "quinze", "dezesseis", "dezessete", "dezoito",
    "dezenove",
]  # fmt: skip
_TENS = [
    "", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta",
    "noventa",
]  # fmt: skip
_HUNDREDS = [
    "", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos", "seiscentos",
    "setecentos", "oitocentos", "novecentos",
]  # fmt: skip
_SCALES = [("", ""), ("mil", "mil"), ("milhão", "milhões"), ("bilhão", "bilhões")]


def _below_thousand(n: int) -> str:
    if n == 100:
        return "cem"
    parts = []
    h, rest = divmod(n, 100)
    if h:
        parts.append(_HUNDREDS[h])
    if rest:
        if rest < 20:
            parts.append(_UNITS[rest])
        else:
            t, u = divmod(rest, 10)
            parts.append(_TENS[t] + (f" e {_UNITS[u]}" if u else ""))
    return " e ".join(parts)


def number_words(n: int) -> str:
    if n == 0:
        return "zero"
    groups = []
    while n:
        n, g = divmod(n, 1000)
        groups.append(g)
    words: list[str] = []
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if not g:
            continue
        singular, plural = _SCALES[i]
        if i == 1:
            text = "mil" if g == 1 else f"{_below_thousand(g)} mil"
        elif i >= 2:
            text = f"{_below_thousand(g)} {singular if g == 1 else plural}"
        else:
            text = _below_thousand(g)
        words.append(text)
    # "e" antes do último grupo quando ele é < 100 ou centena redonda (mil e quinhentos)
    if len(words) > 1 and (groups[0] < 100 or groups[0] % 100 == 0) and groups[0]:
        return " ".join(words[:-1]) + " e " + words[-1]
    return " ".join(words)


def currency_words(value: Decimal | int | float | None) -> str:
    v = q(value)
    reais = int(v)
    cents = int((v - reais) * 100)
    parts = []
    if reais:
        word = number_words(reais)
        # "um milhão de reais", "dois milhões de reais"
        suffix = " de reais" if reais % 1_000_000 == 0 else (" real" if reais == 1 else " reais")
        parts.append(word + suffix)
    if cents:
        parts.append(number_words(cents) + (" centavo" if cents == 1 else " centavos"))
    return " e ".join(parts) if parts else "zero real"
