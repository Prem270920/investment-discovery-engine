"""
API tests for /api/health's data freshness, and for keeping health checks out
of the access log.

Runs the real FastAPI app against a throwaway in-memory SQLite database,
swapped in through the get_db dependency.
"""

import logging
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.api import main as api
from src.storage.database import Base
from src.storage.models import Asset, Price


def _add_asset(scratch_session, symbol, closes_by_day, is_benchmark=False):
    scratch_session.add(Asset(
        symbol=symbol, short_name=symbol, quote_type="ETF", currency="USD",
        listed_exchange="NYSE", underlying_market="US", latest_close=1.0, is_benchmark=is_benchmark,
    ))
    scratch_session.flush()
    for day, close in closes_by_day.items():
        scratch_session.add(Price(symbol=symbol, date=day, open=close, high=close, low=close, close=close, volume=0))


@pytest.fixture
def scratch_session():
    scratch_engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
    )
    Base.metadata.create_all(scratch_engine)
    session_factory = sessionmaker(bind=scratch_engine)
    seeding_session = session_factory()

    def scratch_db():
        request_session = session_factory()
        try:
            yield request_session
        finally:
            request_session.close()

    api.app.dependency_overrides[api.get_db] = scratch_db
    yield seeding_session
    api.app.dependency_overrides.clear()
    seeding_session.close()
    scratch_engine.dispose()


@pytest.fixture
def client(scratch_session):
    return TestClient(api.app)


def test_data_as_of_is_the_latest_asset_price_date(client, scratch_session):
    _add_asset(scratch_session, "VOO", {date(2026, 11, 30): 600.0, date(2026, 12, 1): 601.0})
    # Lagging assets don't hold the date back: it's the newest bar stored.
    _add_asset(scratch_session, "VAS.AX", {date(2026, 11, 28): 100.0})
    scratch_session.commit()

    assert client.get("/api/health").json()["data_as_of"] == "2026-12-01"


def test_benchmark_and_fx_bars_dated_ahead_do_not_move_it(client, scratch_session):
    _add_asset(scratch_session, "VOO", {date(2026, 12, 1): 601.0})
    # FX rolls to the next day's bar while US stocks are still on today's.
    _add_asset(scratch_session, "AUDUSD=X", {date(2026, 12, 2): 0.66}, is_benchmark=True)
    scratch_session.commit()

    assert client.get("/api/health").json()["data_as_of"] == "2026-12-01"


def test_data_as_of_is_null_with_no_prices(client):
    health_body = client.get("/api/health").json()
    assert health_body["data_as_of"] is None
    assert "no assets stored: has the pipeline been run?" in health_body["warnings"]


def test_every_existing_health_field_is_still_there(client, scratch_session):
    _add_asset(scratch_session, "VOO", {date(2026, 12, 1): 601.0})
    scratch_session.commit()
    assert set(client.get("/api/health").json()) == {
        "status", "database_connected", "asset_count", "benchmark_count",
        "metrics_last_computed", "data_as_of", "warnings", "capabilities",
    }


def _access_record(path, status=200):
    # The shape uvicorn gives its access log records.
    return logging.LogRecord(
        "uvicorn.access", logging.INFO, __file__, 0, '%s - "%s %s HTTP/%s" %d',
        ("10.0.0.1:5000", "GET", path, "1.1", status), None,
    )


@pytest.mark.parametrize("path", ["/api/health", "/api/health?probe=render"])
def test_health_check_requests_are_left_out_of_the_access_log(path):
    assert api.SkipHealthCheckAccessLog().filter(_access_record(path)) is False


@pytest.mark.parametrize("path", ["/", "/api/carousels", "/api/healthy", "/api/assets/AAPL/forecast", "/health"])
def test_every_other_request_is_still_logged(path):
    assert api.SkipHealthCheckAccessLog().filter(_access_record(path)) is True


def test_a_failing_health_check_is_still_logged():
    log_filter = api.SkipHealthCheckAccessLog()
    assert log_filter.filter(_access_record("/api/health", status=500)) is True
    assert log_filter.filter(_access_record("/api/health", status=404)) is True


def test_records_of_another_shape_pass_untouched():
    log_filter = api.SkipHealthCheckAccessLog()
    plain_record = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 0, "plain message", None, None)
    assert log_filter.filter(plain_record) is True


def test_the_filter_is_attached_to_uvicorns_access_logger():
    attached = logging.getLogger("uvicorn.access").filters
    assert any(isinstance(log_filter, api.SkipHealthCheckAccessLog) for log_filter in attached)
