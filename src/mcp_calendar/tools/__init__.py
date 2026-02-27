"""Auto-register all tool modules."""

from fastmcp import FastMCP

from hardmcp.config import ProviderConfig
from hardmcp.permissions import PermissionConfig

from mcp_calendar.tools import (
    batch as batch_tools,
    calendars as calendars_tools,
    events as events_tools,
    rsvp as rsvp_tools,
    settings as settings_tools,
    sharing as sharing_tools,
)


def register_all(
    mcp: FastMCP,
    provider_config: ProviderConfig,
    permission_config: PermissionConfig,
    client,
) -> None:
    """Register all tools with the MCP server."""
    calendars_tools.register(mcp, permission_config, client)
    events_tools.register(mcp, permission_config, client)
    rsvp_tools.register(mcp, permission_config, client)
    sharing_tools.register(mcp, permission_config, client)
    settings_tools.register(mcp, permission_config, client)
    batch_tools.register(mcp, permission_config, client)
