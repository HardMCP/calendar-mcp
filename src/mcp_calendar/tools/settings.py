"""Settings tools — calendar settings, colors, reminders."""

import json

from fastmcp import FastMCP

from hardmcp.permissions import PermissionCategory, PermissionConfig
from hardmcp.server import tool_with_permission


def register(mcp: FastMCP, perms: PermissionConfig, client) -> None:
    @tool_with_permission(mcp, perms, PermissionCategory.READ)
    async def get_settings() -> str:
        """Get the current user's calendar settings."""
        data = await client.get_settings()
        return json.dumps(data, indent=2)

    @tool_with_permission(mcp, perms, PermissionCategory.READ)
    async def get_colors() -> str:
        """Get the available calendar and event color definitions."""
        data = await client.get_colors()
        return json.dumps(data, indent=2)

    @tool_with_permission(mcp, perms, PermissionCategory.READ)
    async def list_reminders(calendar_id: str) -> str:
        """List default reminders for a calendar.

        Args:
            calendar_id: The calendar ID.
        """
        data = await client.list_reminders(calendar_id)
        return json.dumps(data, indent=2)

    @tool_with_permission(mcp, perms, PermissionCategory.WRITE)
    async def update_default_reminders(calendar_id: str, reminders: str) -> str:
        """Update default reminders for a calendar.

        Args:
            calendar_id: The calendar ID.
            reminders: JSON array of reminder objects, e.g. [{"method": "popup", "minutes": 10}].
        """
        parsed = json.loads(reminders)
        data = await client.update_default_reminders(calendar_id, parsed)
        return json.dumps(data, indent=2)
