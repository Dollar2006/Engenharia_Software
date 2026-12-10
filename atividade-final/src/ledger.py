"""Modelo, estratégias de benefício e regra de negócio do limite mensal."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

DEFAULT_MONTHLY_LIMIT = Decimal("1000.00")  # R$ 1.000,00
CENT = Decimal("0.01")


class LimitExceededError(Exception):
    """Despesa ultrapassaria o limite mensal; nada é registrado."""


@dataclass(frozen=True)
class Entry:
    amount: Decimal
    description: str
    occurred_on: date
    kind: str = "expense"          # "expense" | "refund"
    cashback: Decimal = Decimal("0.00")
    id: Optional[int] = None
    refers_to: Optional[int] = None  # id da despesa estornada

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Decimal):
            object.__setattr__(self, "amount", Decimal(str(self.amount)))
        if self.amount <= 0:
            raise ValueError("O valor deve ser maior que zero.")
        if self.kind not in ("expense", "refund"):
            raise ValueError("kind inválido.")

    @property
    def month(self) -> str:
        return self.occurred_on.strftime("%Y-%m")


# ---------- Strategy ----------
class DiscountStrategy(ABC):
    @abstractmethod
    def benefit(self, amount: Decimal) -> Decimal: ...


class NoDiscountStrategy(DiscountStrategy):
    def benefit(self, amount: Decimal) -> Decimal:
        return Decimal("0.00")


class TieredCashbackStrategy(DiscountStrategy):
    """Limite inferior INCLUSIVO:
    < 100 -> 0% | 100 <= v < 500 -> 1% | v >= 500 -> 2%."""

    TIERS = [(Decimal("500"), Decimal("0.02")),
             (Decimal("100"), Decimal("0.01"))]

    def benefit(self, amount: Decimal) -> Decimal:
        for floor, rate in self.TIERS:
            if amount >= floor:
                return (amount * rate).quantize(CENT, ROUND_HALF_UP)
        return Decimal("0.00")


# ---------- Regra de negócio ----------
class AccountLedger:
    def __init__(self, repository, strategy: Optional[DiscountStrategy] = None,
                 monthly_limit: Decimal = DEFAULT_MONTHLY_LIMIT) -> None:
        self.repository = repository
        self.strategy = strategy or NoDiscountStrategy()
        self.monthly_limit = Decimal(str(monthly_limit))

    def set_strategy(self, strategy: DiscountStrategy) -> None:
        self.strategy = strategy

    def spent_in(self, month: str) -> Decimal:
        total = Decimal("0.00")
        for e in self.repository.list_by_month(month):
            total += e.amount if e.kind == "expense" else -e.amount
        return total

    def register_expense(self, amount, description: str, when: date) -> Entry:
        entry = Entry(Decimal(str(amount)), description, when)  # valida valor
        if self.spent_in(entry.month) + entry.amount > self.monthly_limit:
            raise LimitExceededError("Limite mensal ultrapassado.")
        entry = Entry(entry.amount, description, when,
                      cashback=self.strategy.benefit(entry.amount))
        return self.repository.add(entry)  # falha de gravação propaga e nada é registrado

    def refund(self, entry_id: int) -> Entry:
        original = self.repository.get(entry_id)
        if original is None or original.kind != "expense":
            raise ValueError("Despesa não encontrada.")
        already = [e for e in self.repository.list_by_month(original.month)
                   if e.kind == "refund" and e.refers_to == entry_id]
        if already:
            raise ValueError("Despesa já estornada.")
        # estorno cai no mês da despesa original e reverte o cashback
        return self.repository.add(Entry(original.amount, f"Estorno: {original.description}",
                                         original.occurred_on, kind="refund",
                                         cashback=original.cashback, refers_to=entry_id))