from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

DEFAULT_MONTHLY_LIMIT = Decimal("1000.00")  # R$ 1.000,00


class LimitExceededError(Exception):
    """Despesa ultrapassaria o limite mensal; nada é registrado."""


@dataclass(frozen=True)
class Entry:
    amount: Decimal
    description: str
    occurred_on: date

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Decimal):
            object.__setattr__(self, "amount", Decimal(str(self.amount)))
        if self.amount <= 0:
            raise ValueError("O valor deve ser maior que zero.")

    @property
    def month(self) -> str:
        return self.occurred_on.strftime("%Y-%m")


class AccountLedger:
    def __init__(self, monthly_limit: Decimal = DEFAULT_MONTHLY_LIMIT) -> None:
        self.monthly_limit = Decimal(str(monthly_limit))
        self._entries: list[Entry] = []

    def spent_in(self, month: str) -> Decimal:
        return sum((e.amount for e in self._entries if e.month == month),
                   Decimal("0.00"))

    def register_expense(self, amount, description: str, when: date) -> Entry:
        entry = Entry(amount, description, when)  # valida zero/negativo
        if self.spent_in(entry.month) + entry.amount > self.monthly_limit:
            raise LimitExceededError("Limite mensal ultrapassado.")
        self._entries.append(entry)
        return entry