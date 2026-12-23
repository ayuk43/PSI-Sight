from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    Table,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, str_enum, uuid_pk
from app.models.enums import ActionKind, IncidentCategory, IncidentStatus, Resolution, Severity
from app.models.signal import Signal
from app.models.site import Site

# Which signals make up an incident. A signal can belong to more than one incident.
incident_signals = Table(
    "incident_signals",
    Base.metadata,
    Column(
        "incident_id",
        ForeignKey("incidents.id", ondelete="RESTRICT"),
        primary_key=True,
    ),
    Column("signal_id", ForeignKey("signals.id", ondelete="RESTRICT"), primary_key=True),
    Column("linked_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_incident_signals_signal_id", "signal_id"),
)


class Incident(TimestampMixin, Base):
    """Signals grouped into one thing a person must deal with."""

    __tablename__ = "incidents"
    __table_args__ = (
        # A closed incident always says when and how it was closed; an open one never does.
        CheckConstraint(
            "(status = 'closed') = (closed_at IS NOT NULL AND resolution IS NOT NULL)",
            name="closed_consistent",
        ),
        Index("ix_incidents_site_id_opened_at", "site_id", "opened_at"),
        Index("ix_incidents_status", "status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # Short number for people: shown as INC-000123.
    number: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True)
    site_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sites.id", ondelete="RESTRICT"))
    category: Mapped[IncidentCategory] = mapped_column(
        str_enum(IncidentCategory, "incident_category")
    )
    severity: Mapped[Severity] = mapped_column(str_enum(Severity, "severity"))
    status: Mapped[IncidentStatus] = mapped_column(
        str_enum(IncidentStatus, "incident_status"),
        default=IncidentStatus.OPEN,
        server_default=IncidentStatus.OPEN.value,
    )
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str | None] = mapped_column(Text)
    # The rule that raised it (e.g. "door_open_and_fuel_drop"); null when raised by a person.
    rule_id: Mapped[str | None] = mapped_column(String(64))
    assigned_to_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution: Mapped[Resolution | None] = mapped_column(str_enum(Resolution, "resolution"))
    first_signal_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_signal_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    site: Mapped[Site] = relationship()
    signals: Mapped[list[Signal]] = relationship(secondary=incident_signals)
    actions: Mapped[list[Action]] = relationship(
        back_populates="incident", order_by="Action.id"
    )

    @property
    def ref(self) -> str:
        return f"INC-{self.number:06d}"


class Action(Base):
    """One step in an incident's timeline. Append-only: corrections are new actions."""

    __tablename__ = "actions"
    __table_args__ = (Index("ix_actions_incident_id_id", "incident_id", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("incidents.id", ondelete="RESTRICT")
    )
    kind: Mapped[ActionKind] = mapped_column(str_enum(ActionKind, "action_kind"))
    # Null means the platform did it (a rule, an escalation timer).
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    note: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Set by the phone app when the action was taken offline and synced later:
    # the id makes the sync safe to repeat, the time records when it really happened.
    client_action_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, unique=True)
    client_recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    incident: Mapped[Incident] = relationship(back_populates="actions")
