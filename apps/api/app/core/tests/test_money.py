from decimal import Decimal

from app.core.extenso import currency_words
from app.core.money import brl, split_amount


def test_brl_and_split() -> None:
    assert brl(Decimal("1234.5")) == "R$ 1.234,50"
    assert brl(0) == "R$ 0,00"
    assert brl(Decimal("1000000")) == "R$ 1.000.000,00"
    parts = split_amount(Decimal("100"), 3)
    assert parts == [Decimal("33.33"), Decimal("33.33"), Decimal("33.34")]
    assert sum(parts) == Decimal("100.00")


def test_currency_words() -> None:
    assert currency_words(1500) == "mil e quinhentos reais"
    assert currency_words(Decimal("1500.50")) == "mil e quinhentos reais e cinquenta centavos"
    assert currency_words(1) == "um real"
    assert currency_words(Decimal("0.01")) == "um centavo"
    assert currency_words(100) == "cem reais"
    assert currency_words(2350) == "dois mil trezentos e cinquenta reais"
    assert currency_words(1_000_000) == "um milhão de reais"
