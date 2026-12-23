from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from geoalchemy2 import WKTElement
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Site, User
from app.models.enums import SiteType, UserRole

BACKEND = Path(__file__).resolve().parents[1]


def alembic_config(url: str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    cfg.attributes["database_url"] = url
    return cfg


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """The test database, rebuilt from the migrations once per test run.

    Going up, down and up again also proves the downgrade works.
    """
    url = get_settings().test_database_url
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set (see .env.example)")
    eng = create_engine(url)
    try:
        with eng.connect():
            pass
    except OperationalError:
        pytest.skip("Test database unreachable. Start it with: docker compose up -d db")

    cfg = alembic_config(url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """A session whose work is rolled back after each test, so tests never see each other."""
    with engine.connect() as conn:
        outer = conn.begin()
        session = Session(bind=conn, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            outer.rollback()


@pytest.fixture
def site(db: Session) -> Site:
    s = Site(
        code="SITE-007",
        name="Bonaberi tower",
        site_type=SiteType.TELECOM_TOWER,
        location=WKTElement("POINT(9.6650 4.0700)", srid=4326),  # lon lat
        region="Littoral",
        timezone="Africa/Douala",
    )
    db.add(s)
    db.flush()
    return s


@pytest.fixture
def operator(db: Session) -> User:
    u = User(
        email="operator@example.com",
        full_name="Test Operator",
        role=UserRole.OPERATOR,
        password_hash="not-a-real-hash",
    )
    db.add(u)
    db.flush()
    return u
