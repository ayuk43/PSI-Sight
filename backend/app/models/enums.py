"""Fixed vocabularies. Changing one needs a migration that updates its CHECK constraint."""

from enum import StrEnum


class UserRole(StrEnum):
    ADMIN = "admin"
    OPERATOR = "operator"  # watches the map, handles incidents
    FIELD_WORKER = "field_worker"  # phone app, responds on site
    MANAGER = "manager"  # reads reports


class Locale(StrEnum):
    EN = "en"
    FR = "fr"


class SiteType(StrEnum):
    TELECOM_TOWER = "telecom_tower"
    POWER = "power"
    DEPOT = "depot"
    SOLAR_FARM = "solar_farm"
    WATER_STATION = "water_station"


class SiteStatus(StrEnum):
    UNKNOWN = "unknown"
    OK = "ok"
    WARNING = "warning"
    ALARM = "alarm"
    OFFLINE = "offline"


class AssetKind(StrEnum):
    EDGE_COMPUTER = "edge_computer"
    DOOR_SENSOR = "door_sensor"
    FUEL_SENSOR = "fuel_sensor"
    POWER_SENSOR = "power_sensor"
    BATTERY = "battery"
    GENERATOR = "generator"
    CAMERA = "camera"
    OTHER = "other"


class SignalKind(StrEnum):
    HEARTBEAT = "heartbeat"
    DOOR_OPEN = "door_open"
    DOOR_CLOSED = "door_closed"
    FUEL_LEVEL = "fuel_level"  # value = litres
    MAINS_POWER = "mains_power"  # value = 1 on, 0 off
    BATTERY_VOLTAGE = "battery_voltage"  # value = volts
    CAMERA_SNAPSHOT = "camera_snapshot"  # media_key points at the image
    DETECTION = "detection"  # person/vehicle detector; payload holds label + confidence


class IncidentCategory(StrEnum):
    INTRUSION = "intrusion"
    FUEL_LOSS = "fuel_loss"
    POWER_FAILURE = "power_failure"
    EQUIPMENT_FAULT = "equipment_fault"
    CONNECTIVITY_LOSS = "connectivity_loss"
    OTHER = "other"


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IncidentStatus(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    IN_PROGRESS = "in_progress"
    CLOSED = "closed"


class Resolution(StrEnum):
    CONFIRMED = "confirmed"
    FALSE_ALARM = "false_alarm"  # reviewed weekly against the false-alert target
    TEST = "test"
    DUPLICATE = "duplicate"


class ActionKind(StrEnum):
    CREATED = "created"
    SIGNAL_LINKED = "signal_linked"
    ACKNOWLEDGED = "acknowledged"
    ASSIGNED = "assigned"
    NOTE = "note"
    ESCALATED = "escalated"
    ALERT_SENT = "alert_sent"
    STATUS_CHANGED = "status_changed"
    CLOSED = "closed"
    REOPENED = "reopened"
