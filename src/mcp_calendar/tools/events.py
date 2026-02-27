"""Event tools — CRUD + search + recurring instances."""

from fastmcp import FastMCP

from hardmcp.models.calendar import Event
from hardmcp.permissions import PermissionCategory, PermissionConfig
from hardmcp.server import tool_with_permission


def register(mcp: FastMCP, perms: PermissionConfig, client) -> None:
    @tool_with_permission(mcp, perms, PermissionCategory.READ)
    async def list_events(
        calendar_id: str,
        time_min: str | None = None,
        time_max: str | None = None,
        max_results: int = 250,
    ) -> str:
        """List events in a calendar, optionally filtered by time range.

        Args:
            calendar_id: The calendar ID.
            time_min: Start of time range (ISO 8601 format).
            time_max: End of time range (ISO 8601 format).
            max_results: Maximum number of events to return.
        """
        data = await client.list_events(calendar_id, time_min, time_max, max_results)
        events = [Event(**d) for d in data]
        return "\n".join(str(e) for e in events)

    @tool_with_permission(mcp, perms, PermissionCategory.READ)
    async def get_event(calendar_id: str, event_id: str) -> str:
        """Get detailed information about a specific event.

        Args:
            calendar_id: The calendar ID.
            event_id: The event ID.
        """
        data = await client.get_event(calendar_id, event_id)
        return str(Event(**data))

    @tool_with_permission(mcp, perms, PermissionCategory.WRITE)
    async def create_event(
        calendar_id: str,
        summary: str,
        start: str,
        end: str,
        description: str = "",
        location: str = "",
        attendees: str = "",
        all_day: bool = False,
    ) -> str:
        """Create a new calendar event.

        Args:
            calendar_id: The calendar ID.
            summary: Event title.
            start: Start time (ISO 8601 format).
            end: End time (ISO 8601 format).
            description: Event description.
            location: Event location.
            attendees: Comma-separated email addresses.
            all_day: Whether this is an all-day event.
        """
        attendee_list = (
            [a.strip() for a in attendees.split(",") if a.strip()] if attendees else None
        )
        data = await client.create_event(
            calendar_id, summary, start, end, description, location, attendee_list, all_day
        )
        return str(Event(**data))

    @tool_with_permission(mcp, perms, PermissionCategory.WRITE)
    async def quick_add_event(calendar_id: str, text: str) -> str:
        """Create an event from natural language text (e.g. "Meeting with Bob tomorrow 3pm").

        Args:
            calendar_id: The calendar ID.
            text: Natural language event description.
        """
        data = await client.quick_add_event(calendar_id, text)
        return str(Event(**data))

    @tool_with_permission(mcp, perms, PermissionCategory.WRITE)
    async def update_event(calendar_id: str, event_id: str, summary: str = "", description: str = "", location: str = "", start: str = "", end: str = "") -> str:
        """Update an existing event.

        Args:
            calendar_id: The calendar ID.
            event_id: The event ID.
            summary: New event title (leave empty to keep current).
            description: New description (leave empty to keep current).
            location: New location (leave empty to keep current).
            start: New start time (leave empty to keep current).
            end: New end time (leave empty to keep current).
        """
        update: dict = {}
        if summary:
            update["summary"] = summary
        if description:
            update["description"] = description
        if location:
            update["location"] = location
        if start:
            update["start"] = start
        if end:
            update["end"] = end
        data = await client.update_event(calendar_id, event_id, update)
        return str(Event(**data))

    @tool_with_permission(mcp, perms, PermissionCategory.WRITE)
    async def move_event(calendar_id: str, event_id: str, destination_calendar_id: str) -> str:
        """Move an event to a different calendar.

        Args:
            calendar_id: The source calendar ID.
            event_id: The event ID.
            destination_calendar_id: The target calendar ID.
        """
        data = await client.move_event(calendar_id, event_id, destination_calendar_id)
        return str(Event(**data))

    @tool_with_permission(mcp, perms, PermissionCategory.DELETE)
    async def delete_event(calendar_id: str, event_id: str) -> str:
        """Delete an event.

        Args:
            calendar_id: The calendar ID.
            event_id: The event ID.
        """
        await client.delete_event(calendar_id, event_id)
        return f"Event {event_id} deleted."

    @tool_with_permission(mcp, perms, PermissionCategory.READ)
    async def list_event_instances(
        calendar_id: str,
        event_id: str,
        time_min: str | None = None,
        time_max: str | None = None,
    ) -> str:
        """List instances of a recurring event.

        Args:
            calendar_id: The calendar ID.
            event_id: The recurring event ID.
            time_min: Start of time range (ISO 8601).
            time_max: End of time range (ISO 8601).
        """
        data = await client.list_event_instances(calendar_id, event_id, time_min, time_max)
        events = [Event(**d) for d in data]
        return "\n".join(str(e) for e in events)

    @tool_with_permission(mcp, perms, PermissionCategory.READ)
    async def search_events(calendar_id: str, query: str) -> str:
        """Search for events by text query.

        Args:
            calendar_id: The calendar ID.
            query: Full-text search query.
        """
        data = await client.search_events(calendar_id, query)
        events = [Event(**d) for d in data]
        return "\n".join(str(e) for e in events)
