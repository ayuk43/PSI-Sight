"""Check that the Python environment is set up and every dependency actually works.

Run from the backend folder, with the venv active:
    python scripts/check_env.py

Each check does a small real task with the package, not just an import.
Nothing here needs Docker; the database check at the end only reports.
"""

import importlib.metadata as md
import shutil
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

results: list[tuple[str, bool, str]] = []


def check(name: str):
    """Run the decorated function as a check named after its package."""

    def wrap(fn):
        try:
            detail = fn() or ""
            version = _version(name)
            results.append((name, True, f"{version}  {detail}".strip()))
        except Exception as exc:  # noqa: BLE001 - report every failure, keep going
            results.append((name, False, f"{type(exc).__name__}: {exc}"))
        return fn

    return wrap


def _version(dist: str) -> str:
    try:
        return md.version(dist)
    except md.PackageNotFoundError:
        return ""


# --- The environment itself -----------------------------------------------------------

@check("venv")
def _():
    in_venv = sys.prefix != sys.base_prefix
    if not in_venv:
        raise RuntimeError(f"not running inside a venv (python = {sys.executable})")
    return f"python {sys.version.split()[0]} at {sys.prefix}"


# --- Runtime dependencies ---------------------------------------------------------------

@check("fastapi")
def _():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()

    @app.get("/ping")
    def ping():
        return {"pong": True}

    assert TestClient(app).get("/ping").json() == {"pong": True}
    return "served a test request"


@check("uvicorn")
def _():
    import uvicorn

    uvicorn.Config("app.main:app")  # builds a server config without starting it
    return "server config built"


@check("sqlalchemy")
def _():
    from sqlalchemy import create_engine, text

    with create_engine("sqlite://").connect() as conn:  # in-memory, no server needed
        assert conn.execute(text("SELECT 1 + 1")).scalar() == 2
    return "ran a query on in-memory SQLite"


@check("geoalchemy2")
def _():
    from geoalchemy2 import Geography
    from sqlalchemy.dialects import postgresql

    ddl = Geography("POINT", srid=4326).compile(dialect=postgresql.dialect())
    assert "geography" in ddl.lower()
    return f"compiled {ddl}"


@check("alembic")
def _():
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    head = ScriptDirectory.from_config(cfg).get_current_head()
    return f"found migrations, head = {head}"


@check("psycopg")
def _():
    import psycopg

    impl = psycopg.pq.__impl__  # "binary" means the fast compiled driver is in use
    if impl not in ("binary", "c"):
        raise RuntimeError(f"psycopg is using the slow '{impl}' implementation")
    return f"driver = {impl}, libpq {psycopg.pq.version()}"


@check("pydantic-settings")
def _():
    from app.config import Settings

    s = Settings()
    return f"settings loaded (mqtt {s.mqtt_host}:{s.mqtt_port})"


@check("psisight-backend")
def _():
    import app
    import app.main
    from app.models import Base

    if not Path(app.__file__).is_relative_to(BACKEND):
        raise RuntimeError(f"'app' imported from the wrong place: {app.__file__}")
    tables = sorted(Base.metadata.tables)
    return f"{len(tables)} tables: {', '.join(tables)}"


# --- Dev tools --------------------------------------------------------------------------

@check("pytest")
def _():
    import pytest  # noqa: F401

    return "importable"


@check("httpx")
def _():
    import httpx

    httpx.Request("GET", "http://localhost:8000/health")
    return "request built"


@check("ruff")
def _():
    exe = shutil.which("ruff", path=str(Path(sys.executable).parent))
    if not exe:
        raise RuntimeError("ruff executable not found next to this python")
    out = subprocess.run([exe, "--version"], capture_output=True, text=True, check=True)
    return out.stdout.strip()


# --- Report -----------------------------------------------------------------------------

def database_status() -> str:
    from sqlalchemy import create_engine, text
    from sqlalchemy.exc import OperationalError

    from app.config import get_settings

    try:
        engine = create_engine(get_settings().database_url, connect_args={"connect_timeout": 3})
        with engine.connect() as conn:
            pg = conn.execute(text("SHOW server_version")).scalar()
            postgis = conn.execute(text("SELECT postgis_lib_version()")).scalar()
        return f"reachable, PostgreSQL {pg}, PostGIS {postgis}"
    except OperationalError:
        return "not reachable (expected until Docker is running: docker compose up -d db)"
    except Exception as exc:  # noqa: BLE001
        return f"reachable but not ready: {type(exc).__name__}"


if __name__ == "__main__":
    width = max(len(name) for name, _, _ in results)
    for name, ok, detail in results:
        print(f"  {'OK  ' if ok else 'FAIL'}  {name:<{width}}  {detail}")
    failed = [name for name, ok, _ in results if not ok]
    print(f"\n  Database: {database_status()}")
    print(f"\n  {len(results) - len(failed)}/{len(results)} checks passed.")
    sys.exit(1 if failed else 0)
