from datetime import date
from decimal import Decimal

import pytest

from src.ledger import (AccountLedger, Entry, LimitExceededError,
                        NoDiscountStrategy, TieredCashbackStrategy)
from src.repository import InMemoryEntryRepository, RepositoryError

D = date(2026, 12, 1)


@pytest.fixture
def ledger():
    return AccountLedger(InMemoryEntryRepository())


@pytest.mark.parametrize("v", [0, -1, "-0.01"])
def test_valor_invalido(ledger, v):
    with pytest.raises(ValueError):
        ledger.register_expense(v, "x", D)


def test_limite_mensal_bloqueia_e_nao_registra(ledger):
    ledger.register_expense(900, "a", D)
    with pytest.raises(LimitExceededError):
        ledger.register_expense("100.01", "b", D)
    assert ledger.spent_in("2026-12") == Decimal("900")


def test_limite_exato_e_permitido(ledger):
    ledger.register_expense(1000, "a", D)
    assert ledger.spent_in("2026-12") == Decimal("1000")


def test_limite_e_por_mes(ledger):
    ledger.register_expense(1000, "a", D)
    ledger.register_expense(1000, "b", date(2027, 1, 1))


def test_estorno_libera_limite(ledger):
    e = ledger.register_expense(1000, "a", D)
    ledger.refund(e.id)
    assert ledger.spent_in("2026-12") == 0
    ledger.register_expense(1000, "b", D)


def test_estorno_duplicado_falha(ledger):
    e = ledger.register_expense(10, "a", D)
    ledger.refund(e.id)
    with pytest.raises(ValueError):
        ledger.refund(e.id)


def test_estorno_inexistente_ou_de_estorno(ledger):
    with pytest.raises(ValueError):
        ledger.refund(99)
    e = ledger.register_expense(10, "a", D)
    r = ledger.refund(e.id)
    with pytest.raises(ValueError):
        ledger.refund(r.id)


def test_falha_de_gravacao_nao_registra():
    class Broken(InMemoryEntryRepository):
        def add(self, entry):
            raise RepositoryError("db off")
    l = AccountLedger(Broken())
    with pytest.raises(RepositoryError):
        l.register_expense(10, "a", D)
    assert l.spent_in("2026-12") == 0


@pytest.mark.parametrize("v,esperado", [
    ("99.99", "0.00"), ("100", "1.00"),      # borda: 100 já é faixa de 1%
    ("499.99", "5.00"), ("500", "10.00"),    # borda: 500 já é faixa de 2%
])
def test_faixas_cashback_nas_bordas(v, esperado):
    assert TieredCashbackStrategy().benefit(Decimal(v)) == Decimal(esperado)


def test_troca_de_strategy(ledger):
    a = ledger.register_expense(200, "a", D)
    ledger.set_strategy(TieredCashbackStrategy())
    b = ledger.register_expense(200, "b", D)
    assert a.cashback == 0 and b.cashback == Decimal("2.00")
    ledger.set_strategy(NoDiscountStrategy())
    assert ledger.register_expense(200, "c", D).cashback == 0


def test_estorno_reverte_cashback(ledger):
    ledger.set_strategy(TieredCashbackStrategy())
    e = ledger.register_expense(500, "a", D)
    assert ledger.refund(e.id).cashback == e.cashback == Decimal("10.00")


def test_estorno_conta_no_mes_da_despesa(ledger):
    e = ledger.register_expense(300, "a", date(2026, 11, 30))
    ledger.refund(e.id)
    assert ledger.spent_in("2026-11") == 0


def test_entry_aceita_float_sem_erro_de_precisao():
    assert Entry(0.1, "x", D).amount == Decimal("0.1")