"""CalendarClient provider registry."""
from __future__ import annotations
from hardmcp.config import ProviderConfig
from mcp_calendar.client import CalendarClient

REGISTRY: dict[str, type[CalendarClient]] = {}

_client: CalendarClient | None = None


def _ensure_registry() -> dict[str, type[CalendarClient]]:
    if not REGISTRY:
        from mcp_calendar.providers.google import GoogleCalendarClient
        from mcp_calendar.providers.outlook import OutlookCalendarClient
        from mcp_calendar.providers.caldav import CalDAVClient
        REGISTRY["google"] = GoogleCalendarClient
        REGISTRY["outlook"] = OutlookCalendarClient
        REGISTRY["caldav"] = CalDAVClient
    return REGISTRY


def create_client(config: ProviderConfig) -> CalendarClient:
    """Create a provider client from config."""
    registry = _ensure_registry()
    ptype = config.provider_type.lower() or "google"
    cls = registry.get(ptype)
    if cls is None:
        raise ValueError(
            f"Unknown mcp-calendar provider type '{ptype}'. Supported: {', '.join(registry)}"
        )
    global _client
    _client = cls(config)
    return _client


def get_client() -> CalendarClient:
    """Get the singleton client. Must call create_client() first."""
    if _client is None:
        raise RuntimeError("No mcp-calendar client initialized. Call create_client() first.")
    return _client
