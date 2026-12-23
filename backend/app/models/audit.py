import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, FetchedValue, ForeignKey, LargeBinary, String, text
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AuditLog(Base):
    """Who viewed, changed, exported or closed what. Tamper-evident.

    The database, not the app, fills id, occurred_at, prev_hash and hash (trigger
    audit_log_chain in the initial migration). Each row's hash covers its contents and
    the previous row's hash, so editing or removing a row breaks the chain.
    SELECT * FROM audit_log_verify() lists the rows where it breaks.

    UPDATE, DELETE and TRUNCATE are rejected by triggers. A database superuser can still
    disable triggers, which is why the chain exists: it shows that tampering happened.
    """

    __tablename__ = "audit_log"

    # From sequence audit_log_id_seq, assigned inside the trigger so ids follow chain order.
    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=False, server_default=FetchedValue()
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=FetchedValue()
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    # Kept as text too, so the entry still reads correctly if the user is renamed.
    actor_label: Mapped[str] = mapped_column(String(320))
    # Dotted verb, e.g. "incident.view", "incident.export", "incident.close", "auth.login".
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str | None] = mapped_column(String(64))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    client_ip: Mapped[str | None] = mapped_column(INET)
    prev_hash: Mapped[bytes | None] = mapped_column(LargeBinary, server_default=FetchedValue())
    hash: Mapped[bytes] = mapped_column(LargeBinary, server_default=FetchedValue())
