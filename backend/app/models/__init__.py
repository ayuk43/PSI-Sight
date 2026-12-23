"""The data model. Import from here so every table is registered on Base.metadata.

The five core records: Site, Asset, Signal, Incident, Action.
Around them: User (who signs in) and AuditLog (who did what).
"""

from app.models.audit import AuditLog
from app.models.base import Base
from app.models.incident import Action, Incident, incident_signals
from app.models.signal import Signal
from app.models.site import Asset, Site
from app.models.user import User

__all__ = [
    "Action",
    "Asset",
    "AuditLog",
    "Base",
    "Incident",
    "Signal",
    "Site",
    "User",
    "incident_signals",
]
