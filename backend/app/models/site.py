from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from geoalchemy2 import Geography, WKBElement
from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint, text, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, str_enum, uuid_pk
from app.models.enums import AssetKind, SiteStatus, SiteType


class Site(TimestampMixin, Base):
    """A place being watched: one tower, substation, depot..."""

    __tablename__ = "sites"
    __table_args__ = (Index("ix_sites_location", "location", postgresql_using="gist"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(32), unique=True)  # e.g. "SITE-007"
    name: Mapped[str] = mapped_column(String(200))
    site_type: Mapped[SiteType] = mapped_column(str_enum(SiteType, "site_type"))
    status: Mapped[SiteStatus] = mapped_column(
        str_enum(SiteStatus, "site_status"),
        default=SiteStatus.UNKNOWN,
        server_default=SiteStatus.UNKNOWN.value,
    )
    # WGS84 longitude/latitude. Geography so distances come back in metres.
    location: Mapped[WKBElement] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False)
    )
    region: Mapped[str | None] = mapped_column(String(100))
    timezone: Mapped[str] = mapped_column(String(64))  # IANA name, e.g. "Africa/Douala"
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Sites are deactivated, never deleted: their history must stay auditable.
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())

    assets: Mapped[list[Asset]] = relationship(back_populates="site")


class Asset(TimestampMixin, Base):
    """A device or piece of equipment at a site: a sensor, the generator, the edge computer."""

    __tablename__ = "assets"
    __table_args__ = (UniqueConstraint("site_id", "device_id"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    site_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sites.id", ondelete="RESTRICT"))
    kind: Mapped[AssetKind] = mapped_column(str_enum(AssetKind, "asset_kind"))
    name: Mapped[str] = mapped_column(String(200))
    # The identifier the edge computer uses for this device in MQTT topics.
    device_id: Mapped[str] = mapped_column(String(64))
    # Model, capacity (e.g. tank litres), thresholds... free-form until patterns settle.
    attributes: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    installed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())

    site: Mapped[Site] = relationship(back_populates="assets")
