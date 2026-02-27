"""RSVP tools — accept, decline, tentative."""

import json

from fastmcp import FastMCP

from hardmcp.permissions import PermissionCategory, PermissionConfig
from hardmcp.server import tool_with_permission


def register(mcp: FastMCP, perms: PermissionConfig, client) -> None:
    @tool_with_permission(mcp, perms, PermissionCategory.WRITE)
    async def accept_event(calendar_id: str, event_id: str) -> str:
        """Accept a calendar event invitation.

        Args:
            calendar_id: The calendar ID.
            event_id: The event ID.
        """
        data = await client.accept_event(calendar_id, event_id)
        return json.dumps(data, indent=2)

    @tool_with_permission(mcp, perms, PermissionCategory.WRITE)
    async def decline_event(calendar_id: str, event_id: str) -> str:
        """Decline a calendar event invitation.

        Args:
            calendar_id: The calendar ID.
            event_id: The event ID.
        """
        data = await client.decline_event(calendar_id, event_id)
        return json.dumps(data, indent=2)

    @tool_with_permission(mcp, perms, PermissionCategory.WRITE)
    async def tentative_event(calendar_id: str, event_id: str) -> str:
        """Tentatively accept a calendar event invitation.

        Args:
            calendar_id: The calendar ID.
            event_id: The event ID.
        """
        data = await client.tentative_event(calendar_id, event_id)
        return json.dumps(data, indent=2)
