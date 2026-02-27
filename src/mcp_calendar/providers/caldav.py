"""CalDAV client."""

from __future__ import annotations

import asyncio
import re
import uuid
from datetime import datetime, timedelta

from hardmcp.client import BaseClient
from hardmcp.config import ProviderConfig
from mcp_calendar.client import CalendarClient


def _to_ical_dt(dt_str: str) -> str:
    """Convert an ISO datetime string to iCalendar DATETIME format (YYYYMMDDTHHmmSSZ)."""
    dt_str = dt_str.strip()
    # Already in ical format
    if re.match(r"^\d{8}T\d{6}Z?$", dt_str):
        return dt_str if dt_str.endswith("Z") else dt_str + "Z"
    # Strip timezone info for naive conversion
    clean = dt_str.replace("Z", "").replace("+00:00", "")
    # Handle 'T' separator or space
    clean = clean.replace(" ", "T")
    try:
        dt = datetime.fromisoformat(clean)
    except ValueError:
        # Fallback: strip everything non-numeric and hope for the best
        digits = re.sub(r"[^\d]", "", dt_str)
        return digits[:14] + "Z" if len(digits) >= 14 else digits + "Z"
    return dt.strftime("%Y%m%dT%H%M%SZ")


def _make_vevent(
    uid: str,
    summary: str,
    dtstart: str,
    dtend: str,
    description: str = "",
    location: str = "",
    all_day: bool = False,
    attendees: list[str] | None = None,
    recurrence: list[str] | None = None,
) -> str:
    """Build a minimal VCALENDAR/VEVENT string."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//hardmcp//mcp-calendar//EN",
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"SUMMARY:{_ical_escape(summary)}",
    ]
    if all_day:
        lines.append(f"DTSTART;VALUE=DATE:{dtstart[:10].replace('-', '')}")
        lines.append(f"DTEND;VALUE=DATE:{dtend[:10].replace('-', '')}")
    else:
        lines.append(f"DTSTART:{_to_ical_dt(dtstart)}")
        lines.append(f"DTEND:{_to_ical_dt(dtend)}")
    if description:
        lines.append(f"DESCRIPTION:{_ical_escape(description)}")
    if location:
        lines.append(f"LOCATION:{_ical_escape(location)}")
    if attendees:
        for email in attendees:
            lines.append(f"ATTENDEE;RSVP=TRUE:mailto:{email}")
    if recurrence:
        for rule in recurrence:
            lines.append(rule if rule.startswith("RRULE:") else f"RRULE:{rule}")
    lines.append(f"DTSTAMP:{datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')}")
    lines += ["END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(lines)


def _ical_escape(text: str) -> str:
    """Escape special characters for iCalendar text values."""
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def _ical_unescape(text: str) -> str:
    """Unescape iCalendar text values."""
    return (
        text.replace("\\n", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
    )


def _parse_ical_dt(value: str) -> str:
    """Parse an iCalendar datetime value to ISO format string."""
    value = value.strip()
    # DATE-only: YYYYMMDD
    if re.match(r"^\d{8}$", value):
        return f"{value[:4]}-{value[4:6]}-{value[6:8]}"
    # DATETIME: YYYYMMDDTHHmmSS(Z)
    clean = value.replace("Z", "")
    if re.match(r"^\d{8}T\d{6}$", clean):
        return (
            f"{clean[:4]}-{clean[4:6]}-{clean[6:8]}"
            f"T{clean[9:11]}:{clean[11:13]}:{clean[13:15]}"
        )
    return value


def _extract_vevent_field(ical_data: str, field: str) -> str:
    """Extract a single field value from VEVENT ical data."""
    for line in _unfold_ical(ical_data):
        # Match both "FIELD:value" and "FIELD;PARAMS:value"
        if line.startswith(field + ":") or line.startswith(field + ";"):
            _, _, value = line.partition(":")
            return value.strip()
    return ""


def _unfold_ical(ical_data: str) -> list[str]:
    """Unfold continuation lines in iCalendar data."""
    lines: list[str] = []
    for raw_line in ical_data.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw_line.startswith((" ", "\t")) and lines:
            lines[-1] += raw_line[1:]
        else:
            lines.append(raw_line)
    return lines


def _extract_attendees(ical_data: str) -> list[str]:
    """Extract attendee email addresses from ical data."""
    attendees: list[str] = []
    for line in _unfold_ical(ical_data):
        if line.upper().startswith("ATTENDEE"):
            # Extract mailto: value
            match = re.search(r"mailto:([^\s;,]+)", line, re.IGNORECASE)
            if match:
                attendees.append(match.group(1))
    return attendees


def _extract_recurrence(ical_data: str) -> list[str]:
    """Extract RRULE lines from ical data."""
    rules: list[str] = []
    for line in _unfold_ical(ical_data):
        if line.upper().startswith("RRULE:"):
            rules.append(line)
    return rules


def _vevent_to_dict(event_obj, calendar_id: str = "") -> dict:
    """Convert a caldav Event object to a plain dict matching Event model shape."""
    ical_data = str(event_obj.data) if hasattr(event_obj, "data") else str(event_obj)
    url = str(event_obj.url) if hasattr(event_obj, "url") else ""

    uid = _extract_vevent_field(ical_data, "UID")
    summary = _ical_unescape(_extract_vevent_field(ical_data, "SUMMARY"))
    description = _ical_unescape(_extract_vevent_field(ical_data, "DESCRIPTION"))
    location = _ical_unescape(_extract_vevent_field(ical_data, "LOCATION"))
    dtstart_raw = _extract_vevent_field(ical_data, "DTSTART")
    dtend_raw = _extract_vevent_field(ical_data, "DTEND")
    status = _extract_vevent_field(ical_data, "STATUS")
    organizer = _extract_vevent_field(ical_data, "ORGANIZER")
    dtstamp = _extract_vevent_field(ical_data, "DTSTAMP")
    created = _extract_vevent_field(ical_data, "CREATED")
    last_modified = _extract_vevent_field(ical_data, "LAST-MODIFIED")

    # Determine if all-day
    all_day = False
    for line in _unfold_ical(ical_data):
        if line.startswith("DTSTART") and "VALUE=DATE" in line.upper():
            all_day = True
            break

    attendees = _extract_attendees(ical_data)
    recurrence = _extract_recurrence(ical_data)

    # Clean organizer: strip mailto: prefix
    if organizer:
        organizer_match = re.search(r"mailto:([^\s;,]+)", organizer, re.IGNORECASE)
        if organizer_match:
            organizer = organizer_match.group(1)

    return {
        "id": url or uid,
        "calendar_id": calendar_id,
        "title": summary,
        "description": description,
        "location": location,
        "start": _parse_ical_dt(dtstart_raw) if dtstart_raw else "",
        "end": _parse_ical_dt(dtend_raw) if dtend_raw else "",
        "all_day": all_day,
        "recurring": len(recurrence) > 0,
        "recurrence": recurrence,
        "status": status,
        "organizer": organizer,
        "attendees": attendees,
        "reminders": [],
        "html_link": "",
        "created": _parse_ical_dt(created) if created else "",
        "updated": _parse_ical_dt(last_modified or dtstamp) if (last_modified or dtstamp) else "",
    }


def _calendar_to_dict(cal_obj, primary: bool = False) -> dict:
    """Convert a caldav Calendar object to a plain dict matching Calendar model shape."""
    url = str(cal_obj.url) if hasattr(cal_obj, "url") else ""
    name = ""
    if hasattr(cal_obj, "name"):
        name = cal_obj.name or ""
    # Some CalDAV libs expose props dict
    props = getattr(cal_obj, "props", {}) or {}
    description = ""
    color = ""
    timezone = ""
    if props:
        description = str(props.get("{urn:ietf:params:xml:ns:caldav}calendar-description", ""))
        color = str(props.get("{http://apple.com/ns/ical/}calendar-color", ""))
        timezone = str(props.get("{urn:ietf:params:xml:ns:caldav}calendar-timezone", ""))

    return {
        "id": url,
        "name": name,
        "description": description,
        "timezone": timezone,
        "color": color,
        "primary": primary,
        "access_role": "",
    }


def _parse_quick_add(text: str) -> tuple[str, str, str]:
    """Parse a quick-add text string into (summary, start_iso, end_iso).

    Supports basic patterns:
      - "Meeting tomorrow 2pm"
      - "Lunch at noon"
      - "Call at 3:30pm"

    Falls back to a 1-hour event starting now if parsing fails.
    """
    now = datetime.utcnow()

    # Try to find a time pattern
    time_match = re.search(
        r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|AM|PM)?", text
    )
    hour = now.hour
    minute = 0
    if time_match:
        hour = int(time_match.group(1))
        minute = int(time_match.group(2) or 0)
        ampm = (time_match.group(3) or "").lower()
        if ampm == "pm" and hour < 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0

    # Try to find date cues
    day = now
    text_lower = text.lower()
    if "tomorrow" in text_lower:
        day = now + timedelta(days=1)
    elif "next week" in text_lower:
        day = now + timedelta(days=7)

    start = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
    end = start + timedelta(hours=1)

    # Summary is the text minus the time/date parts
    summary = text.strip()

    return (
        summary,
        start.strftime("%Y-%m-%dT%H:%M:%S"),
        end.strftime("%Y-%m-%dT%H:%M:%S"),
    )


def _set_attendee_partstat(ical_data: str, partstat: str) -> str:
    """Modify ATTENDEE PARTSTAT in iCalendar data."""
    lines = _unfold_ical(ical_data)
    new_lines: list[str] = []
    for line in lines:
        if line.upper().startswith("ATTENDEE"):
            # Replace or add PARTSTAT
            if "PARTSTAT=" in line.upper():
                line = re.sub(
                    r"PARTSTAT=[^;:]+",
                    f"PARTSTAT={partstat}",
                    line,
                    flags=re.IGNORECASE,
                )
            else:
                # Insert PARTSTAT before the colon
                colon_idx = line.index(":")
                line = line[:colon_idx] + f";PARTSTAT={partstat}" + line[colon_idx:]
        new_lines.append(line)
    return "\r\n".join(new_lines)


class CalDAVClient(CalendarClient, BaseClient):
    """CalDAV client using the caldav library."""

    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        import caldav as caldav_lib

        self._dav = caldav_lib.DAVClient(
            url=config.base_url,
            username=config.extra.get("username", ""),
            password=config.extra.get("password", config.token),
        )
        self._principal = None

    async def _get_principal(self):
        if self._principal is None:
            self._principal = await asyncio.to_thread(self._dav.principal)
        return self._principal

    async def _get_calendar_obj(self, calendar_id: str):
        """Find a calendar object by its URL (used as ID)."""
        principal = await self._get_principal()
        calendars = await asyncio.to_thread(principal.calendars)
        for cal in calendars:
            if str(cal.url) == calendar_id:
                return cal
        raise ValueError(f"Calendar not found: {calendar_id}")

    async def close(self) -> None:
        pass  # caldav library doesn't need explicit cleanup

    # --- Calendars ---

    async def list_calendars(self) -> list[dict]:
        principal = await self._get_principal()
        calendars = await asyncio.to_thread(principal.calendars)
        return [
            _calendar_to_dict(cal, primary=(i == 0))
            for i, cal in enumerate(calendars)
        ]

    async def get_calendar(self, calendar_id: str) -> dict:
        cal = await self._get_calendar_obj(calendar_id)
        return _calendar_to_dict(cal)

    async def create_calendar(self, name: str, description: str = "") -> dict:
        principal = await self._get_principal()
        cal_id = str(uuid.uuid4())
        kwargs: dict = {"name": name, "cal_id": cal_id}
        if description:
            kwargs["supported_calendar_component_set"] = ["VEVENT"]
        cal = await asyncio.to_thread(
            lambda: principal.make_calendar(**kwargs)
        )
        # Try to set description via properties if provided
        if description:
            try:
                await asyncio.to_thread(
                    lambda: cal.set_properties(
                        [
                            caldav_prop(
                                "{urn:ietf:params:xml:ns:caldav}calendar-description",
                                description,
                            )
                        ]
                    )
                )
            except Exception:
                pass  # Not all servers support setting description
        return _calendar_to_dict(cal)

    async def update_calendar(self, calendar_id: str, data: dict) -> dict:
        cal = await self._get_calendar_obj(calendar_id)
        # Build property list from data
        props: list = []
        if "name" in data:
            props.append(
                _dav_prop("{DAV:}displayname", data["name"])
            )
        if "description" in data:
            props.append(
                _dav_prop(
                    "{urn:ietf:params:xml:ns:caldav}calendar-description",
                    data["description"],
                )
            )
        if "color" in data:
            props.append(
                _dav_prop(
                    "{http://apple.com/ns/ical/}calendar-color",
                    data["color"],
                )
            )
        if props:
            await asyncio.to_thread(lambda: cal.set_properties(props))
        return _calendar_to_dict(cal)

    async def delete_calendar(self, calendar_id: str) -> None:
        cal = await self._get_calendar_obj(calendar_id)
        await asyncio.to_thread(cal.delete)

    async def clear_calendar(self, calendar_id: str) -> None:
        cal = await self._get_calendar_obj(calendar_id)
        events = await asyncio.to_thread(cal.events)
        for event in events:
            await asyncio.to_thread(event.delete)

    # --- Events ---

    async def list_events(
        self,
        calendar_id: str,
        time_min: str | None = None,
        time_max: str | None = None,
        max_results: int = 250,
    ) -> list[dict]:
        cal = await self._get_calendar_obj(calendar_id)
        if time_min and time_max:
            start_dt = datetime.fromisoformat(time_min.replace("Z", "+00:00"))
            end_dt = datetime.fromisoformat(time_max.replace("Z", "+00:00"))
            events = await asyncio.to_thread(
                lambda: cal.date_search(start=start_dt, end=end_dt, expand=True)
            )
        elif time_min:
            start_dt = datetime.fromisoformat(time_min.replace("Z", "+00:00"))
            end_dt = start_dt + timedelta(days=365)
            events = await asyncio.to_thread(
                lambda: cal.date_search(start=start_dt, end=end_dt, expand=True)
            )
        else:
            events = await asyncio.to_thread(cal.events)
        return [
            _vevent_to_dict(ev, calendar_id) for ev in events[:max_results]
        ]

    async def get_event(self, calendar_id: str, event_id: str) -> dict:
        cal = await self._get_calendar_obj(calendar_id)
        try:
            event = await asyncio.to_thread(
                lambda: cal.event_by_url(event_id)
            )
        except Exception:
            # Fallback: search through all events by UID
            events = await asyncio.to_thread(cal.events)
            event = None
            for ev in events:
                ev_data = str(ev.data) if hasattr(ev, "data") else ""
                uid = _extract_vevent_field(ev_data, "UID")
                if uid == event_id or str(ev.url) == event_id:
                    event = ev
                    break
            if event is None:
                raise ValueError(f"Event not found: {event_id}")
        return _vevent_to_dict(event, calendar_id)

    async def create_event(
        self,
        calendar_id: str,
        summary: str,
        start: str,
        end: str,
        description: str = "",
        location: str = "",
        attendees: list[str] | None = None,
        all_day: bool = False,
        recurrence: list[str] | None = None,
        reminders: dict | None = None,
    ) -> dict:
        cal = await self._get_calendar_obj(calendar_id)
        uid = str(uuid.uuid4())
        ical_data = _make_vevent(
            uid=uid,
            summary=summary,
            dtstart=start,
            dtend=end,
            description=description,
            location=location,
            all_day=all_day,
            attendees=attendees,
            recurrence=recurrence,
        )
        event = await asyncio.to_thread(
            lambda: cal.save_event(ical_data)
        )
        return _vevent_to_dict(event, calendar_id)

    async def update_event(self, calendar_id: str, event_id: str, data: dict) -> dict:
        cal = await self._get_calendar_obj(calendar_id)
        # Fetch the existing event
        try:
            event = await asyncio.to_thread(
                lambda: cal.event_by_url(event_id)
            )
        except Exception:
            events = await asyncio.to_thread(cal.events)
            event = None
            for ev in events:
                if str(ev.url) == event_id:
                    event = ev
                    break
            if event is None:
                raise ValueError(f"Event not found: {event_id}")

        ical_data = str(event.data)

        # Replace fields in ical data
        field_map = {
            "title": "SUMMARY",
            "summary": "SUMMARY",
            "description": "DESCRIPTION",
            "location": "LOCATION",
            "status": "STATUS",
        }
        for key, ical_field in field_map.items():
            if key in data:
                new_value = _ical_escape(str(data[key]))
                # Try to replace existing field
                replaced = False
                new_lines: list[str] = []
                for line in _unfold_ical(ical_data):
                    if line.startswith(ical_field + ":") or line.startswith(ical_field + ";"):
                        new_lines.append(f"{ical_field}:{new_value}")
                        replaced = True
                    else:
                        new_lines.append(line)
                if not replaced:
                    # Insert before END:VEVENT
                    final_lines: list[str] = []
                    for line in new_lines:
                        if line.strip() == "END:VEVENT":
                            final_lines.append(f"{ical_field}:{new_value}")
                        final_lines.append(line)
                    new_lines = final_lines
                ical_data = "\r\n".join(new_lines)

        # Handle start/end time updates
        if "start" in data:
            all_day = data.get("all_day", False)
            new_lines = []
            for line in _unfold_ical(ical_data):
                if line.startswith("DTSTART"):
                    if all_day:
                        new_lines.append(f"DTSTART;VALUE=DATE:{data['start'][:10].replace('-', '')}")
                    else:
                        new_lines.append(f"DTSTART:{_to_ical_dt(data['start'])}")
                else:
                    new_lines.append(line)
            ical_data = "\r\n".join(new_lines)

        if "end" in data:
            all_day = data.get("all_day", False)
            new_lines = []
            for line in _unfold_ical(ical_data):
                if line.startswith("DTEND"):
                    if all_day:
                        new_lines.append(f"DTEND;VALUE=DATE:{data['end'][:10].replace('-', '')}")
                    else:
                        new_lines.append(f"DTEND:{_to_ical_dt(data['end'])}")
                else:
                    new_lines.append(line)
            ical_data = "\r\n".join(new_lines)

        event.data = ical_data
        await asyncio.to_thread(event.save)
        return _vevent_to_dict(event, calendar_id)

    async def delete_event(self, calendar_id: str, event_id: str) -> None:
        cal = await self._get_calendar_obj(calendar_id)
        try:
            event = await asyncio.to_thread(
                lambda: cal.event_by_url(event_id)
            )
        except Exception:
            events = await asyncio.to_thread(cal.events)
            event = None
            for ev in events:
                if str(ev.url) == event_id:
                    event = ev
                    break
            if event is None:
                raise ValueError(f"Event not found: {event_id}")
        await asyncio.to_thread(event.delete)

    async def quick_add_event(self, calendar_id: str, text: str) -> dict:
        summary, start, end = _parse_quick_add(text)
        return await self.create_event(
            calendar_id=calendar_id,
            summary=summary,
            start=start,
            end=end,
        )

    async def move_event(
        self, calendar_id: str, event_id: str, destination_calendar_id: str
    ) -> dict:
        # Get event data from source
        event_data = await self.get_event(calendar_id, event_id)

        # Create the event in the destination calendar
        result = await self.create_event(
            calendar_id=destination_calendar_id,
            summary=event_data.get("title", ""),
            start=event_data.get("start", ""),
            end=event_data.get("end", ""),
            description=event_data.get("description", ""),
            location=event_data.get("location", ""),
            attendees=event_data.get("attendees"),
            all_day=event_data.get("all_day", False),
            recurrence=event_data.get("recurrence"),
        )

        # Delete from source
        await self.delete_event(calendar_id, event_id)
        return result

    async def list_event_instances(
        self,
        calendar_id: str,
        event_id: str,
        time_min: str | None = None,
        time_max: str | None = None,
    ) -> list[dict]:
        cal = await self._get_calendar_obj(calendar_id)

        # Determine the time range for expansion
        if time_min:
            start_dt = datetime.fromisoformat(time_min.replace("Z", "+00:00"))
        else:
            start_dt = datetime.utcnow()
        if time_max:
            end_dt = datetime.fromisoformat(time_max.replace("Z", "+00:00"))
        else:
            end_dt = start_dt + timedelta(days=365)

        # Use date_search with expand=True to get individual occurrences
        events = await asyncio.to_thread(
            lambda: cal.date_search(start=start_dt, end=end_dt, expand=True)
        )

        # Filter to only those matching the event_id (by UID or URL)
        instances: list[dict] = []
        for ev in events:
            ev_data = str(ev.data) if hasattr(ev, "data") else ""
            uid = _extract_vevent_field(ev_data, "UID")
            if uid == event_id or str(ev.url) == event_id:
                instances.append(_vevent_to_dict(ev, calendar_id))
        return instances

    async def search_events(self, calendar_id: str, query: str) -> list[dict]:
        cal = await self._get_calendar_obj(calendar_id)
        try:
            # Try the caldav library's search method first
            results = await asyncio.to_thread(
                lambda: cal.search(todo=False, event=True, text=query)
            )
            return [_vevent_to_dict(ev, calendar_id) for ev in results]
        except Exception:
            # Fallback: get all events and filter client-side
            events = await asyncio.to_thread(cal.events)
            query_lower = query.lower()
            matches: list[dict] = []
            for ev in events:
                ev_dict = _vevent_to_dict(ev, calendar_id)
                if (
                    query_lower in ev_dict.get("title", "").lower()
                    or query_lower in ev_dict.get("description", "").lower()
                    or query_lower in ev_dict.get("location", "").lower()
                ):
                    matches.append(ev_dict)
            return matches

    # --- RSVP ---

    async def accept_event(self, calendar_id: str, event_id: str) -> dict:
        return await self._rsvp_event(calendar_id, event_id, "ACCEPTED")

    async def decline_event(self, calendar_id: str, event_id: str) -> dict:
        return await self._rsvp_event(calendar_id, event_id, "DECLINED")

    async def tentative_event(self, calendar_id: str, event_id: str) -> dict:
        return await self._rsvp_event(calendar_id, event_id, "TENTATIVE")

    async def _rsvp_event(
        self, calendar_id: str, event_id: str, partstat: str
    ) -> dict:
        cal = await self._get_calendar_obj(calendar_id)
        try:
            event = await asyncio.to_thread(
                lambda: cal.event_by_url(event_id)
            )
        except Exception:
            events = await asyncio.to_thread(cal.events)
            event = None
            for ev in events:
                if str(ev.url) == event_id:
                    event = ev
                    break
            if event is None:
                raise ValueError(f"Event not found: {event_id}")

        ical_data = str(event.data)
        new_ical = _set_attendee_partstat(ical_data, partstat)
        event.data = new_ical
        await asyncio.to_thread(event.save)
        return _vevent_to_dict(event, calendar_id)

    # --- Free/Busy ---

    async def get_free_busy(
        self, time_min: str, time_max: str, calendars: list[str] | None = None
    ) -> dict:
        start_dt = datetime.fromisoformat(time_min.replace("Z", "+00:00"))
        end_dt = datetime.fromisoformat(time_max.replace("Z", "+00:00"))

        result: dict[str, list[dict]] = {}
        target_calendars = calendars or []

        if not target_calendars:
            # Use all calendars
            principal = await self._get_principal()
            cals = await asyncio.to_thread(principal.calendars)
            target_calendars = [str(c.url) for c in cals]

        for cal_id in target_calendars:
            try:
                cal = await self._get_calendar_obj(cal_id)
                fb = await asyncio.to_thread(
                    lambda c=cal: c.freebusy_request(start_dt, end_dt)
                )
                # Parse free/busy response
                slots: list[dict] = []
                if fb and hasattr(fb, "data"):
                    fb_data = str(fb.data)
                    for line in _unfold_ical(fb_data):
                        if line.startswith("FREEBUSY"):
                            _, _, value = line.partition(":")
                            parts = value.split("/")
                            if len(parts) == 2:
                                slots.append(
                                    {
                                        "start": _parse_ical_dt(parts[0]),
                                        "end": _parse_ical_dt(parts[1]),
                                    }
                                )
                result[cal_id] = slots
            except Exception:
                # Some servers don't support freebusy; fall back to listing events
                try:
                    events = await self.list_events(
                        cal_id, time_min=time_min, time_max=time_max
                    )
                    result[cal_id] = [
                        {"start": ev["start"], "end": ev["end"]}
                        for ev in events
                        if ev.get("start") and ev.get("end")
                    ]
                except Exception:
                    result[cal_id] = []

        return {"calendars": result}

    # --- Sharing / ACL (not supported for CalDAV) ---

    async def list_calendar_acl(self, calendar_id: str) -> list[dict]:
        return []

    async def create_calendar_acl(
        self, calendar_id: str, scope_type: str, scope_value: str, role: str
    ) -> dict:
        raise NotImplementedError(
            "CalDAV ACL management is vendor-specific and not supported by this provider."
        )

    async def delete_calendar_acl(self, calendar_id: str, rule_id: str) -> None:
        raise NotImplementedError(
            "CalDAV ACL management is vendor-specific and not supported by this provider."
        )

    # --- Reminders / Notifications ---

    async def list_reminders(self, calendar_id: str) -> list[dict]:
        # Return a default reminder as a best-effort
        return [{"method": "display", "minutes": 15}]

    async def update_default_reminders(
        self, calendar_id: str, reminders: list[dict]
    ) -> dict:
        # No-op for CalDAV; alarms are per-event in iCalendar
        return {"reminders": reminders}

    # --- Settings ---

    async def get_settings(self) -> dict:
        return {}

    async def get_colors(self) -> dict:
        return {}


def _dav_prop(name: str, value: str):
    """Create a DAV property tuple for set_properties.

    The caldav library's set_properties expects either
    lxml elements or (tag, value) tuples depending on version.
    We use the simple approach of returning a dict-like pair.
    """
    try:
        from lxml import etree

        ns, _, local = name[1:].partition("}")
        el = etree.Element(f"{{{ns}}}{local}")
        el.text = value
        return el
    except ImportError:
        # Fallback: return as tuple — some caldav versions accept this
        return (name, value)


def caldav_prop(name: str, value: str):
    """Public alias for _dav_prop for use in create_calendar."""
    return _dav_prop(name, value)
