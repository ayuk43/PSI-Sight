# Psi-Sight

A platform that watches remote infrastructure sites (starting with telecom towers and power sites),
turns raw sensor signals into clear incidents, and helps a person respond. It records every
action in an audit log, and it keeps working when a site's network connection drops.

Out of scope by design: no facial recognition, no tracking of named people, nothing that acts on its own.

## Layout

```
backend/          FastAPI app, data model, migrations, tests
  app/models/     Site, Asset, Signal, Incident, Action, User, AuditLog
  migrations/     Alembic migrations (0001 = initial schema)
  tests/          Schema tests (run against a real PostGIS database)
infra/            Mosquitto and Postgres config used by docker-compose
docker-compose.yml
```

## Getting started

Needs [Docker Desktop](https://www.docker.com/products/docker-desktop/) and Python 3.12+.

```bash
cp .env.example .env              # then set POSTGRES_PASSWORD (and the same password in the URLs)
docker compose up -d db mqtt      # PostGIS on :5432, MQTT on :1883

cd backend
python -m venv .venv
.venv/Scripts/activate            # Windows; on Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head              # create the schema
uvicorn app.main:app --reload     # http://localhost:8000/health
pytest                            # schema tests (use the psisight_test database)
```

Or run everything in containers with `docker compose up --build`. The API applies migrations when it starts.

## Data model

Everything rests on five linked records. Keep these clean and new data sources can be added later
without a rebuild.

```mermaid
erDiagram
    SITE ||--o{ ASSET : has
    SITE ||--o{ SIGNAL : reports
    ASSET |o--o{ SIGNAL : "comes from"
    SITE ||--o{ INCIDENT : "happens at"
    INCIDENT }o--o{ SIGNAL : "groups (incident_signals)"
    INCIDENT ||--o{ ACTION : "timeline"
    USER |o--o{ ACTION : "takes"
    USER |o--o{ INCIDENT : "assigned to"
    USER |o--o{ AUDIT_LOG : "did"
```

| Record | What it is |
|---|---|
| **Site** | A place being watched. Has a map point (PostGIS geography, so distances are in metres). Deactivated, never deleted. |
| **Asset** | A device or piece of equipment at a site: door sensor, fuel sensor, camera, edge computer... |
| **Signal** | One raw reading or event. Never edited once stored. |
| **Incident** | Signals grouped into one thing a person must handle. Has a status and, once closed, a resolution. |
| **Action** | One step in an incident's timeline. Append-only: corrections are new actions. |

### Rules the database enforces

- **Safe catch-up after a network cut.** Each signal carries a `message_id` created by the edge
  computer. Resending a message is harmless, because the second copy is ignored
  (`INSERT ... ON CONFLICT (message_id) DO NOTHING`). `edge_seq` shows gaps.
- **Two clocks.** `observed_at` is when the site says it happened; `received_at` is when the platform
  stored it. The difference measures the "signal to alert under 30 seconds" target and shows how far
  behind a site is after a cut.
- **Offline phone actions sync once.** Each action can carry a `client_action_id` and
  `client_recorded_at` from the phone.
- **Closed means explained.** A closed incident must have `closed_at` and a `resolution`
  (`confirmed`, `false_alarm`, `test`, `duplicate`). False alarms are then easy to count for the weekly review.
- **Fixed vocabularies.** Fixed lists like site types and signal kinds are checked by the database.
  Adding a value means changing [backend/app/models/enums.py](backend/app/models/enums.py) and writing a migration.
- **An audit log nobody can quietly edit.**
  - Triggers reject `UPDATE`, `DELETE` and `TRUNCATE` on `audit_log` and `actions`.
  - Each audit row stores a SHA-256 hash of its contents plus the previous row's hash.
  - `SELECT * FROM audit_log_verify();` returns no rows when the log is intact. Otherwise it lists every row that was edited or removed, even if someone with full database rights switched the triggers off.
  - It cannot detect rows removed from the very end of the log. Cover that by copying the latest hash elsewhere, for example into the weekly report.

### Changing the schema

1. Edit the models in `backend/app/models/`.
2. `alembic revision --autogenerate -m "what changed"`, then **read and fix** the generated file.
   Autogenerate misses CHECK constraints and triggers.
3. `alembic upgrade head`, then `pytest`. `test_migration_matches_models` fails if the models and the
   migrations disagree.

## Known gaps (planned)

- No sign-in, roles enforcement or API endpoints beyond `/health` yet (phase 2).
- MQTT allows anonymous access. Phase 5 adds per-site credentials, access rules and TLS.
- `totp_secret` must be encrypted at rest before the pilot.
- The app connects as the database owner, who could drop the audit triggers. Before the pilot, run
  the app as a separate role with `INSERT`/`SELECT` only on `audit_log`.
- One deployment serves one customer. There are no organisation or tenant columns.
