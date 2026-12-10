import psycopg
from datetime import date
from src.ledger import AccountLedger, TieredCashbackStrategy, LimitExceededError
from src.repository import PostgresEntryRepository

conn = psycopg.connect("postgresql://ledger:ledger123@localhost:5432/ledger")
ledger = AccountLedger(PostgresEntryRepository(conn), TieredCashbackStrategy())
d = date(2026, 12, 1)

e = ledger.register_expense(500, "Eletro", d)
print("Registrado:", e.id, e.cashback)      # 1 10.00
print("Gasto no mês:", ledger.spent_in("2026-12"))

ledger.refund(e.id)
print("Após estorno:", ledger.spent_in("2026-12"))  # 0.00

try:
    ledger.register_expense(1500, "Estoura", d)
except LimitExceededError as err:
    print("Bloqueado:", err)