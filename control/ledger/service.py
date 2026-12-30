from __future__ import annotations

import sqlite3
import threading
import uuid
from decimal import Decimal
from pathlib import Path


class BudgetExhausted(Exception):
    pass


class LedgerService:
    def __init__(self, database_url: str = "sqlite:///./regulator.db") -> None:
        path = database_url.removeprefix("sqlite:///")
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._connect()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5.0, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        migration = Path("contracts/migrations/001_ledger.sql")
        with self._lock, self._connect() as connection:
            connection.executescript(migration.read_text())

    def ensure_envelope(self, tenant: str, hard_cap_usd: Decimal) -> str:
        envelope_id = f"env_{tenant}"
        with self._lock, self._connect() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO envelopes (id, tenant, hard_cap_usd, spent_usd, reserved_usd, version) "
                "VALUES (?, ?, ?, '0', '0', 0)",
                (envelope_id, tenant, str(hard_cap_usd)),
            )
            connection.execute(
                "UPDATE envelopes SET hard_cap_usd = ? WHERE id = ?",
                (str(hard_cap_usd), envelope_id),
            )
        return envelope_id

    def _values(self, envelope_id: str) -> tuple[Decimal, Decimal, Decimal]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT spent_usd, reserved_usd, hard_cap_usd FROM envelopes WHERE id = ?",
                (envelope_id,),
            ).fetchone()
        if row is None:
            raise KeyError(envelope_id)
        return Decimal(row["spent_usd"]), Decimal(row["reserved_usd"]), Decimal(row["hard_cap_usd"])

    def reserve(self, envelope_id: str, amount_usd: Decimal, ttl_seconds: int = 60) -> str:
        reservation_id = f"res_{uuid.uuid4().hex}"
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT spent_usd, reserved_usd, hard_cap_usd FROM envelopes WHERE id = ?",
                (envelope_id,),
            ).fetchone()
            if row is None:
                raise KeyError(envelope_id)
            spent, reserved, cap = (
                Decimal(row["spent_usd"]),
                Decimal(row["reserved_usd"]),
                Decimal(row["hard_cap_usd"]),
            )
            if spent + reserved + amount_usd > cap:
                raise BudgetExhausted
            version = connection.execute(
                "SELECT version FROM envelopes WHERE id = ?", (envelope_id,)
            ).fetchone()["version"]
            connection.execute(
                "INSERT INTO reservations (id, envelope_id, amount_usd, expires_at, state) "
                "VALUES (?, ?, ?, datetime('now', ?), 'open')",
                (reservation_id, envelope_id, str(amount_usd), f"+{ttl_seconds} seconds"),
            )
            connection.execute(
                "INSERT INTO ledger_entries "
                "(id, envelope_id, debit_account, credit_account, amount_usd, kind, created_at, reservation_id) "
                "VALUES (?, ?, 'provider', ?, ?, 'RESERVE', datetime('now'), ?)",
                (f"txn_{uuid.uuid4().hex}", envelope_id, envelope_id, str(amount_usd), reservation_id),
            )
            connection.execute(
                "UPDATE envelopes SET reserved_usd = ?, version = ? WHERE id = ?",
                (str(reserved + amount_usd), version + 1, envelope_id),
            )
        return reservation_id

    def debit(self, reservation_id: str, actual_usd: Decimal, call_id: str = "") -> None:
        with self._lock, self._connect() as connection:
            reservation = connection.execute(
                "SELECT envelope_id, amount_usd, state FROM reservations WHERE id = ?",
                (reservation_id,),
            ).fetchone()
            if reservation is None or reservation["state"] != "open":
                return
            envelope_id = reservation["envelope_id"]
            reserved_amount = Decimal(reservation["amount_usd"])
            envelope = connection.execute(
                "SELECT spent_usd, reserved_usd, version FROM envelopes WHERE id = ?",
                (envelope_id,),
            ).fetchone()
            spent = Decimal(envelope["spent_usd"])
            reserved = Decimal(envelope["reserved_usd"])
            remainder = max(reserved_amount - actual_usd, Decimal(0))
            connection.execute(
                "UPDATE reservations SET state = 'debited' WHERE id = ?", (reservation_id,)
            )
            connection.execute(
                "INSERT INTO ledger_entries "
                "(id, envelope_id, debit_account, credit_account, amount_usd, kind, created_at, reservation_id) "
                "VALUES (?, ?, ?, 'provider', ?, 'DEBIT', datetime('now'), ?)",
                (f"txn_{uuid.uuid4().hex}", envelope_id, envelope_id, str(actual_usd), reservation_id),
            )
            if remainder:
                connection.execute(
                    "INSERT INTO ledger_entries "
                    "(id, envelope_id, debit_account, credit_account, amount_usd, kind, created_at, reservation_id) "
                    "VALUES (?, ?, 'provider', ?, ?, 'RELEASE', datetime('now'), ?)",
                    (f"txn_{uuid.uuid4().hex}", envelope_id, envelope_id, str(remainder), reservation_id),
                )
            connection.execute(
                "UPDATE envelopes SET spent_usd = ?, reserved_usd = ?, version = ? WHERE id = ?",
                (str(spent + actual_usd), str(max(reserved - reserved_amount, Decimal(0))),
                 envelope["version"] + 1, envelope_id),
            )

    def release_expired(self) -> int:
        released = 0
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT id, envelope_id, amount_usd FROM reservations "
                "WHERE state = 'open' AND expires_at <= datetime('now')"
            ).fetchall()
            for row in rows:
                envelope = connection.execute(
                    "SELECT reserved_usd, version FROM envelopes WHERE id = ?",
                    (row["envelope_id"],),
                ).fetchone()
                amount = Decimal(row["amount_usd"])
                reserved = Decimal(envelope["reserved_usd"])
                connection.execute(
                    "UPDATE reservations SET state = 'expired' WHERE id = ?", (row["id"],)
                )
                connection.execute(
                    "INSERT INTO ledger_entries "
                    "(id, envelope_id, debit_account, credit_account, amount_usd, kind, created_at, reservation_id) "
                    "VALUES (?, ?, 'provider', ?, ?, 'RELEASE', datetime('now'), ?)",
                    (f"txn_{uuid.uuid4().hex}", row["envelope_id"], row["envelope_id"], str(amount), row["id"]),
                )
                connection.execute(
                    "UPDATE envelopes SET reserved_usd = ?, version = ? WHERE id = ?",
                    (str(max(reserved - amount, Decimal(0))), envelope["version"] + 1, row["envelope_id"]),
                )
                released += 1
        return released

    def snapshot(self, envelope_id: str) -> dict[str, str]:
        spent, reserved, cap = self._values(envelope_id)
        return {
            "spent": f"{spent:.6f}",
            "reserved": f"{reserved:.6f}",
            "remaining": f"{max(cap - spent - reserved, Decimal(0)):.6f}",
            "cap": f"{cap:.6f}",
        }

    def reconcile(self, provider_invoice_usd: Decimal) -> Decimal:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT amount_usd FROM ledger_entries WHERE kind = 'DEBIT'"
            ).fetchall()
        ledger_total = sum((Decimal(row["amount_usd"]) for row in rows), Decimal(0))
        return ledger_total - provider_invoice_usd
