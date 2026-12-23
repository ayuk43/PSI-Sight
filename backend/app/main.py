from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.db import engine

app = FastAPI(title="Psi-Sight", version="0.1.0")


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness plus a database check, so the demo can show what is down."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        database = "ok"
    except OperationalError:
        database = "unreachable"
    return {"status": "ok" if database == "ok" else "degraded", "database": database}
