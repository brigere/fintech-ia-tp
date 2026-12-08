"""Both repositories must behave the same."""

from datetime import date, datetime

import pytest

from stock_advisor.adapters.storage.memory import InMemoryRepository
from stock_advisor.adapters.storage.sqlite import SqliteRepository
from stock_advisor.domain.models import Bar, Decision, Lot, Profile, Risk

LOT = Lot(ticker="KO", quantity=1.5, entry_price=60.25, acquired=date(2026, 1, 2))
BAR = Bar(day=date(2026, 12, 7), open=1, high=2, low=0.5, close=1.5, volume=100)


@pytest.fixture(params=["memory", "sqlite"])
def repository(request, tmp_path):
    if request.param == "memory":
        return InMemoryRepository()
    return SqliteRepository(tmp_path / "test.db")


def test_starts_empty_with_default_profile(repository):
    assert repository.load_lots() == []
    assert repository.load_profile() == Profile()
    assert repository.load_prices("KO") is None


def test_saving_lots_replaces_them(repository):
    repository.save_lots([LOT, LOT])
    repository.save_lots([LOT])
    assert repository.load_lots() == [LOT]


def test_profile_and_prices_round_trip(repository):
    profile = Profile(risk=Risk.AGGRESSIVE, horizon="Long", expected_return_pct=15)
    fetched_at = datetime(2026, 12, 8, 12, 30)
    repository.save_profile(profile)
    repository.save_prices("KO", fetched_at, [BAR])
    assert repository.load_profile() == profile
    assert repository.load_prices("KO") == (fetched_at, [BAR])


def test_sqlite_data_survives_a_restart(tmp_path):
    SqliteRepository(tmp_path / "test.db").save_lots([LOT])
    assert SqliteRepository(tmp_path / "test.db").load_lots() == [LOT]


def test_decisions_are_kept_in_order(repository):
    first = Decision(at=datetime(2026, 12, 8), model="m", ticker="KO", proposed="Buy",
                     final="Hold", accepted=False, reasons=["less cautious"])
    second = first.model_copy(update={"proposed": "Hold", "accepted": True, "reasons": []})
    repository.log_decision(first)
    repository.log_decision(second)
    assert repository.decisions() == [first, second]
