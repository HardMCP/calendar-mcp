"""Batch / convenience tools — agenda, free slots, bulk operations."""

import json
from datetime import datetime, timedelta, timezone

from fastmcp import FastMCP

from hardmcp.models.calendar import Event
from hardmcp.permissions import PermissionCategory, PermissionConfig
from hardmcp.server import tool_with_permission


def register(mcp: FastMCP, perms: PermissionConfig, client) -> None:
    @tool_with_permission(mcp, perms, PermissionCategory.READ)
    async def get_today_agenda(calendar_id: str) -> str:
        """Get all events for today.

        Args:
            calendar_id: The calendar ID.
        """
        now = datetime.now(timezone.utc)
        start = now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        end = (now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).isoformat()
        data = await client.list_events(calendar_id, start, end)
        events = [Event(**d) for d in data]
        return "\n".join(str(e) for e in events) if events else "No events today."

    @tool_with_permission(mcp, perms, PermissionCategory.READ)
    async def get_week_agenda(calendar_id: str) -> str:
        """Get all events for the current week (Monday to Sunday).

        Args:
            calendar_id: The calendar ID.
        """
        now = datetime.now(timezone.utc)
        monday = now - timedelta(days=now.weekday())
        start = monday.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        end = (monday + timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        data = await client.list_events(calendar_id, start, end)
        events = [Event(**d) for d in data]
        return "\n".join(str(e) for e in events) if events else "No events this week."

    @tool_with_permission(mcp, perms, PermissionCategory.READ)
    async def find_free_slots(
        calendar_id: str,
        date: str,
        duration_minutes: int = 30,
        start_hour: int = 9,
        end_hour: int = 17,
    ) -> str:
        """Find free time slots on a given date.

        Args:
            calendar_id: The calendar ID.
            date: The date to check (YYYY-MM-DD format).
            duration_minutes: Minimum slot duration in minutes.
            start_hour: Start of working hours (0-23).
            end_hour: End of working hours (0-23).
        """
        time_min = f"{date}T{start_hour:02d}:00:00Z"
        time_max = f"{date}T{end_hour:02d}:00:00Z"
        busy_data = await client.get_free_busy(time_min, time_max, [calendar_id])

        # Extract busy periods
        busy_periods: list[tuple[str, str]] = []
        calendars = busy_data.get("calendars", {})
        for cal_busy in calendars.values():
            if isinstance(cal_busy, list):
                for slot in cal_busy:
                    busy_periods.append((slot.get("start", ""), slot.get("end", "")))

        # Find gaps
        slots: list[str] = []
        current = time_min
        for bstart, bend in sorted(busy_periods):
            if bstart > current:
                slots.append(f"{current} - {bstart}")
            if bend > current:
                current = bend
        if current < time_max:
            slots.append(f"{current} - {time_max}")

        return "\n".join(slots) if slots else "No free slots found."

    @tool_with_permission(mcp, perms, PermissionCategory.WRITE)
    async def batch_rsvp(calendar_id: str, event_ids: str, response: str) -> str:
        """Respond to multiple event invitations at once.

        Args:
            calendar_id: The calendar ID.
            event_ids: Comma-separated event IDs.
            response: Response type (accept, decline, tentative).
        """
        ids = [eid.strip() for eid in event_ids.split(",") if eid.strip()]
        results: list[str] = []
        for eid in ids:
            if response == "accept":
                await client.accept_event(calendar_id, eid)
            elif response == "decline":
                await client.decline_event(calendar_id, eid)
            elif response == "tentative":
                await client.tentative_event(calendar_id, eid)
            results.append(f"{eid}: {response}")
        return "\n".join(results)

    @tool_with_permission(mcp, perms, PermissionCategory.READ)
    async def export_events_batch(
        calendar_id: str,
        time_min: str,
        time_max: str,
    ) -> str:
        """Export all events in a time range as a summary.

        Args:
            calendar_id: The calendar ID.
            time_min: Start of time range (ISO 8601 format).
            time_max: End of time range (ISO 8601 format).
        """
        data = await client.list_events(calendar_id, time_min, time_max, max_results=2500)
        events = [Event(**d) for d in data]
        return "\n".join(str(e) for e in events) if events else "No events in range."
