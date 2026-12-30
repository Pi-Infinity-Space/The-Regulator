from decimal import Decimal

from control.ledger.service import BudgetExhausted, LedgerService


def test_reserve_debit_release(tmp_path):
    database = tmp_path / "ledger.db"
    ledger = LedgerService(f"sqlite:///{database}")
    ledger.initialize()
    envelope = ledger.ensure_envelope("test", Decimal(1))

    reservation = ledger.reserve(envelope, Decimal("0.20"))
    ledger.debit(reservation, Decimal("0.10"))

    snapshot = ledger.snapshot(envelope)
    assert snapshot["spent"] == "0.100000"
    assert snapshot["reserved"] == "0.000000"
    assert snapshot["remaining"] == "0.900000"


def test_hard_cap(tmp_path):
    ledger = LedgerService(f"sqlite:///{tmp_path / 'ledger.db'}")
    ledger.initialize()
    envelope = ledger.ensure_envelope("test", Decimal("0.10"))
    ledger.reserve(envelope, Decimal("0.10"))
    try:
        ledger.reserve(envelope, Decimal("0.01"))
        raise AssertionError("expected BudgetExhausted")
    except BudgetExhausted:
        pass
