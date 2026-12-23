"""The schema does what the roadmap needs: safe catch-up, a clean incident flow,
and an audit log nobody can quietly edit."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from geoalchemy2 import WKTElement
from sqlalchemy import Engine, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.models import Action, Asset, AuditLog, Base, Incident, Signal, Site, User
from app.models.enums import (
    ActionKind,
    AssetKind,
    IncidentCategory,
    IncidentStatus,
    Resolution,
    Severity,
    SignalKind,
    SiteType,
    UserRole,
)

NOW = datetime(2026, 12, 23, 14, 0, tzinfo=UTC)


def _only_model_tables(obj, name, type_, reflected, compare_to):  # noqa: ANN001
    return not (type_ == "table" and reflected and compare_to is None)


def test_migration_matches_models(engine: Engine) -> None:
    """If this fails, a model changed without a migration (or the reverse)."""
    with engine.connect() as conn:
        ctx = MigrationContext.configure(
            conn, opts={"include_object": _only_model_tables, "compare_type": True}
        )
        assert compare_metadata(ctx, Base.metadata) == []


# --- Signals -------------------------------------------------------------------------


def _signal_row(site: Site, message_id: uuid.UUID, **kw) -> dict:
    return {
        "message_id": message_id,
        "site_id": site.id,
        "kind": SignalKind.DOOR_OPEN,
        "observed_at": NOW,
        **kw,
    }


def test_resent_signal_is_stored_once(db: Session, site: Site) -> None:
    """Catch-up after a network cut may resend messages; each is kept exactly once."""
    message_id = uuid.uuid4()
    # RETURNING gives the new id when stored, nothing when ignored as a duplicate.
    # (rowcount is not reliable for inserts run through the ORM session.)
    stmt = (
        insert(Signal)
        .values(_signal_row(site, message_id, edge_seq=41))
        .on_conflict_do_nothing(index_elements=["message_id"])
        .returning(Signal.id)
    )

    assert db.execute(stmt).scalar_one_or_none() is not None  # stored
    assert db.execute(stmt).scalar_one_or_none() is None  # resent: ignored
    count = db.scalar(select(func.count()).where(Signal.message_id == message_id))
    assert count == 1


def test_signal_keeps_site_time_and_server_time(db: Session, site: Site) -> None:
    observed = datetime.now(UTC) - timedelta(hours=20)  # recorded during a network cut
    sig = Signal(message_id=uuid.uuid4(), site_id=site.id, kind=SignalKind.HEARTBEAT,
                 observed_at=observed)
    db.add(sig)
    db.flush()
    db.refresh(sig)
    assert sig.observed_at == observed
    assert sig.received_at is not None and sig.received_at > observed


def test_signals_cannot_be_edited(db: Session, site: Site) -> None:
    sig = Signal(message_id=uuid.uuid4(), site_id=site.id, kind=SignalKind.FUEL_LEVEL,
                 value=480.0, unit="L", observed_at=NOW)
    db.add(sig)
    db.flush()
    with pytest.raises(DBAPIError, match="append-only"), db.begin_nested():
        db.execute(text("UPDATE signals SET value = 999 WHERE id = :id"), {"id": sig.id})


def test_unknown_vocabulary_is_rejected_by_the_database(db: Session) -> None:
    with pytest.raises(IntegrityError), db.begin_nested():
        db.execute(text(
            "INSERT INTO sites (code, name, site_type, location, timezone) "
            "VALUES ('X-1', 'x', 'castle', 'SRID=4326;POINT(0 0)', 'UTC')"
        ))


# --- Incidents and their timeline ------------------------------------------------------


def test_theft_runs_from_signal_to_closed_incident(
    db: Session, site: Site, operator: User
) -> None:
    """The roadmap's Gate B flow, at the data level: door + fuel drop -> one incident -> closed."""
    door = Asset(site_id=site.id, kind=AssetKind.DOOR_SENSOR, name="Shelter door",
                 device_id="door-1")
    tank = Asset(site_id=site.id, kind=AssetKind.FUEL_SENSOR, name="Generator tank",
                 device_id="fuel-1", attributes={"capacity_l": 1000})
    db.add_all([door, tank])
    db.flush()

    door_open = Signal(message_id=uuid.uuid4(), site_id=site.id, asset_id=door.id,
                       kind=SignalKind.DOOR_OPEN, observed_at=NOW)
    fuel_drop = Signal(message_id=uuid.uuid4(), site_id=site.id, asset_id=tank.id,
                       kind=SignalKind.FUEL_LEVEL, value=310.0, unit="L",
                       observed_at=NOW + timedelta(minutes=6))

    incident = Incident(
        site_id=site.id,
        category=IncidentCategory.FUEL_LOSS,
        severity=Severity.HIGH,
        title="Door open and fuel dropping",
        rule_id="door_open_and_fuel_drop",
        signals=[door_open, fuel_drop],
        first_signal_at=door_open.observed_at,
        last_signal_at=fuel_drop.observed_at,
    )
    db.add(incident)
    db.flush()
    assert incident.status == IncidentStatus.OPEN

    for kind, actor in [
        (ActionKind.CREATED, None),
        (ActionKind.ACKNOWLEDGED, operator.id),
        (ActionKind.ASSIGNED, operator.id),
    ]:
        db.add(Action(incident_id=incident.id, kind=kind, actor_user_id=actor))
    incident.status = IncidentStatus.CLOSED
    incident.closed_at = NOW + timedelta(hours=1)
    incident.resolution = Resolution.CONFIRMED
    db.add(Action(incident_id=incident.id, kind=ActionKind.CLOSED, actor_user_id=operator.id,
                  note="Padlock cut, 170 L missing. Police report filed."))
    db.flush()
    db.refresh(incident)

    assert incident.ref.startswith("INC-")
    assert {s.kind for s in incident.signals} == {SignalKind.DOOR_OPEN, SignalKind.FUEL_LEVEL}
    assert [a.kind for a in incident.actions] == [
        ActionKind.CREATED, ActionKind.ACKNOWLEDGED, ActionKind.ASSIGNED, ActionKind.CLOSED,
    ]


def test_closed_incident_must_say_how_it_was_resolved(db: Session, site: Site) -> None:
    incident = Incident(site_id=site.id, category=IncidentCategory.INTRUSION,
                        severity=Severity.MEDIUM, title="Door open",
                        status=IncidentStatus.CLOSED, closed_at=NOW)  # no resolution
    with pytest.raises(IntegrityError, match="closed_consistent"), db.begin_nested():
        db.add(incident)
        db.flush()


def test_timeline_actions_cannot_be_edited_or_removed(db: Session, site: Site) -> None:
    incident = Incident(site_id=site.id, category=IncidentCategory.INTRUSION,
                        severity=Severity.LOW, title="Door open")
    db.add(incident)
    db.flush()
    action = Action(incident_id=incident.id, kind=ActionKind.NOTE, note="Checked camera")
    db.add(action)
    db.flush()

    for sql in ("UPDATE actions SET note = 'nothing to see' WHERE id = :id",
                "DELETE FROM actions WHERE id = :id"):
        with pytest.raises(DBAPIError, match="append-only"), db.begin_nested():
            db.execute(text(sql), {"id": action.id})


def test_offline_phone_action_syncs_once(db: Session, site: Site, operator: User) -> None:
    incident = Incident(site_id=site.id, category=IncidentCategory.INTRUSION,
                        severity=Severity.LOW, title="Door open")
    db.add(incident)
    db.flush()
    client_id = uuid.uuid4()
    row = {"incident_id": incident.id, "kind": ActionKind.NOTE, "actor_user_id": operator.id,
           "note": "On site, door secured", "client_action_id": client_id,
           "client_recorded_at": NOW}
    stmt = (
        insert(Action)
        .values(row)
        .on_conflict_do_nothing(index_elements=["client_action_id"])
        .returning(Action.id)
    )
    assert db.execute(stmt).scalar_one_or_none() is not None  # first sync: stored
    assert db.execute(stmt).scalar_one_or_none() is None  # repeated sync: ignored


# --- Sites and users -----------------------------------------------------------------


def test_find_sites_near_a_point(db: Session, site: Site) -> None:
    far = Site(code="SITE-099", name="Garoua depot", site_type=SiteType.DEPOT,
               location=WKTElement("POINT(13.40 9.30)", srid=4326), timezone="Africa/Douala")
    db.add(far)
    db.flush()
    douala = func.ST_GeogFromText("SRID=4326;POINT(9.7043 4.0511)")
    nearby = db.scalars(
        select(Site.code).where(func.ST_DWithin(Site.location, douala, 25_000))  # metres
    ).all()
    assert nearby == ["SITE-007"]


def test_email_is_stored_lowercase(db: Session) -> None:
    with pytest.raises(IntegrityError, match="email_lowercase"), db.begin_nested():
        db.add(User(email="Someone@Example.com", full_name="x", role=UserRole.MANAGER,
                    password_hash="x"))
        db.flush()


# --- Audit log -----------------------------------------------------------------------


def _audit(db: Session, n: int) -> list[AuditLog]:
    rows = [AuditLog(actor_label="operator@example.com", action="incident.view",
                     entity_type="incident", entity_id=f"INC-{i:06d}",
                     details={"screen": "timeline"}, client_ip="10.0.0.5")
            for i in range(n)]
    db.add_all(rows)
    db.flush()
    for r in rows:
        db.refresh(r)
    return rows


def _verify(db: Session) -> list[tuple[int, str]]:
    return [tuple(r) for r in db.execute(text("SELECT row_id, problem FROM audit_log_verify()"))]


def test_audit_rows_are_chained(db: Session) -> None:
    rows = _audit(db, 3)
    assert rows[0].prev_hash is None
    assert rows[1].prev_hash == rows[0].hash
    assert rows[2].prev_hash == rows[1].hash
    assert all(len(r.hash) == 32 for r in rows)  # SHA-256
    assert [r.id for r in rows] == sorted(r.id for r in rows)
    assert _verify(db) == []


def test_audit_log_rejects_edits_and_deletes(db: Session) -> None:
    (row,) = _audit(db, 1)
    for sql in ("UPDATE audit_log SET action = 'nothing' WHERE id = :id",
                "DELETE FROM audit_log WHERE id = :id"):
        with pytest.raises(DBAPIError, match="append-only"), db.begin_nested():
            db.execute(text(sql), {"id": row.id})
    with pytest.raises(DBAPIError, match="append-only"), db.begin_nested():
        db.execute(text("TRUNCATE audit_log CASCADE"))


def _bypass_triggers(db: Session, sql: str, **params) -> None:
    """What an attacker with superuser rights could do: switch triggers off and edit."""
    db.execute(text("SET LOCAL session_replication_role = replica"))
    db.execute(text(sql), params)
    db.execute(text("SET LOCAL session_replication_role = origin"))


def test_audit_verify_detects_an_edited_row(db: Session) -> None:
    rows = _audit(db, 3)
    _bypass_triggers(db, "UPDATE audit_log SET action = 'incident.nothing' WHERE id = :id",
                     id=rows[1].id)
    problems = _verify(db)
    assert [p[0] for p in problems] == [rows[1].id]
    assert "edited" in problems[0][1]


def test_audit_verify_detects_a_removed_row(db: Session) -> None:
    rows = _audit(db, 3)
    _bypass_triggers(db, "DELETE FROM audit_log WHERE id = :id", id=rows[1].id)
    problems = _verify(db)
    assert [p[0] for p in problems] == [rows[2].id]
    assert "removed" in problems[0][1]
