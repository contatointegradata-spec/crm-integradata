"""Dinheiro em BRL: Decimal sempre (nunca float) e formatação pt-BR."""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def q(value: Decimal | int | float | str | None) -> Decimal:
    """Arredonda para centavos (meio para cima, como no comércio)."""
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def brl(value: Decimal | int | float | None) -> str:
    """Decimal('1234.5') -> 'R$ 1.234,50'."""
    v = q(value)
    sign = "-" if v < 0 else ""
    whole, cents = f"{abs(v):.2f}".split(".")
    groups = f"{int(whole):,}".replace(",", ".")
    return f"{sign}R$ {groups},{cents}"


def split_amount(total: Decimal, parts: int) -> list[Decimal]:
    """Divide em parcelas iguais; a última absorve a diferença de centavos.
    split_amount(100, 3) -> [33.33, 33.33, 33.34]"""
    if parts <= 0:
        return []
    base = (q(total) / parts).quantize(CENT, rounding="ROUND_DOWN")
    values = [base] * parts
    values[-1] = q(total) - base * (parts - 1)
    return values
