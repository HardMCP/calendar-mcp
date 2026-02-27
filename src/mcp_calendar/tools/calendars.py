"""Calendar tools — CRUD for calendars."""

from fastmcp import FastMCP

from hardmcp.models.calendar import Calendar
from hardmcp.permissions import PermissionCategory, PermissionConfig
from hardmcp.server import tool_with_permission


def register(mcp: FastMCP, perms: PermissionConfig, client) -> None:
    @tool_with_permission(mcp, perms, PermissionCategory.READ)
    async def list_calendars() -> str:
        """List all calendars accessible to the authenticated user."""
        data = await client.list_calendars()
        cals = [Calendar(**d) for d in data]
        return "\n".join(str(c) for c in cals)

    @tool_with_permission(mcp, perms, PermissionCategory.READ)
    async def get_calendar(calendar_id: str) -> str:
        """Get detailed information about a specific calendar.

        Args:
            calendar_id: The calendar ID.
        """
        data = await client.get_calendar(calendar_id)
        return str(Calendar(**data))

    @tool_with_permission(mcp, perms, PermissionCategory.WRITE)
    async def create_calendar(name: str, description: str = "") -> str:
        """Create a new calendar.

        Args:
            name: Calendar name.
            description: Calendar description.
        """
        data = await client.create_calendar(name, description)
        return str(Calendar(**data))

    @tool_with_permission(mcp, perms, PermissionCategory.WRITE)
    async def update_calendar(calendar_id: str, name: str = "", description: str = "", timezone: str = "") -> str:
        """Update a calendar's properties.

        Args:
            calendar_id: The calendar ID.
            name: New calendar name (leave empty to keep current).
            description: New description (leave empty to keep current).
            timezone: New timezone (leave empty to keep current).
        """
        update: dict = {}
        if name:
            update["name"] = name
        if description:
            update["description"] = description
        if timezone:
            update["timezone"] = timezone
        data = await client.update_calendar(calendar_id, update)
        return str(Calendar(**data))

    @tool_with_permission(mcp, perms, PermissionCategory.DELETE)
    async def delete_calendar(calendar_id: str) -> str:
        """Delete a calendar permanently.

        Args:
            calendar_id: The calendar ID.
        """
        await client.delete_calendar(calendar_id)
        return f"Calendar {calendar_id} deleted."

    @tool_with_permission(mcp, perms, PermissionCategory.DELETE)
    async def clear_calendar(calendar_id: str) -> str:
        """Clear all events from a calendar without deleting the calendar itself.

        Args:
            calendar_id: The calendar ID.
        """
        await client.clear_calendar(calendar_id)
        return f"Calendar {calendar_id} cleared."
