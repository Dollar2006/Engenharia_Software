from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import replace
from typing import Optional

from src.ledger import Entry


class RepositoryError(Exception):
    """Falha ao gravar/consultar no armazenamento."""


class EntryRepository(ABC):
    @abstractmethod
    def add(self, entry: Entry) -> Entry: ...

    @abstractmethod
    def get(self, entry_id: int) -> Optional[Entry]: ...

    @abstractmethod
    def list_by_month(self, month: str) -> list[Entry]: ...


class InMemoryEntryRepository(EntryRepository):
    """Implementação para testes (sem banco)."""

    def __init__(self) -> None:
        self._items: dict[int, Entry] = {}
        self._next = 1

    def add(self, entry: Entry) -> Entry:
        saved = replace(entry, id=self._next)
        self._items[self._next] = saved
        self._next += 1
        return saved

    def get(self, entry_id: int) -> Optional[Entry]:
        return self._items.get(entry_id)

    def list_by_month(self, month: str) -> list[Entry]:
        return [e for e in self._items.values() if e.month == month]


class PostgresEntryRepository(EntryRepository):
    """PostgreSQL via psycopg (v3). Recebe uma conexão já configurada."""

    DDL = """
    CREATE TABLE IF NOT EXISTS entries (
        id SERIAL PRIMARY KEY,
        amount NUMERIC(12,2) NOT NULL CHECK (amount > 0),
        description TEXT NOT NULL,
        occurred_on DATE NOT NULL,
        kind VARCHAR(10) NOT NULL CHECK (kind IN ('expense','refund')),
        cashback NUMERIC(12,2) NOT NULL DEFAULT 0,
        refers_to INTEGER REFERENCES entries(id)
    )"""

    def __init__(self, conn) -> None:
        self.conn = conn
        with conn.cursor() as cur:
            cur.execute(self.DDL)
        conn.commit()

    def add(self, entry: Entry) -> Entry:
        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO entries (amount, description, occurred_on, kind, cashback, refers_to)"
                    " VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                    (entry.amount, entry.description, entry.occurred_on,
                     entry.kind, entry.cashback, entry.refers_to),
                )
                new_id = cur.fetchone()[0]
            self.conn.commit()
        except Exception as exc:
            self.conn.rollback()
            raise RepositoryError(str(exc)) from exc
        return replace(entry, id=new_id)

    @staticmethod
    def _row(r) -> Entry:
        return Entry(id=r[0], amount=r[1], description=r[2], occurred_on=r[3],
                     kind=r[4], cashback=r[5], refers_to=r[6])

    _COLS = "id, amount, description, occurred_on, kind, cashback, refers_to"

    def get(self, entry_id: int) -> Optional[Entry]:
        with self.conn.cursor() as cur:
            cur.execute(f"SELECT {self._COLS} FROM entries WHERE id=%s", (entry_id,))
            r = cur.fetchone()
        return self._row(r) if r else None

    def list_by_month(self, month: str) -> list[Entry]:
        with self.conn.cursor() as cur:
            cur.execute(
                f"SELECT {self._COLS} FROM entries WHERE to_char(occurred_on,'YYYY-MM')=%s ORDER BY id",
                (month,),
            )
            return [self._row(r) for r in cur.fetchall()]