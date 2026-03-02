"""Outlook Calendar client via COM automation (Windows only)."""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timedelta

from hardmcp.client import BaseClient
from hardmcp.config import ProviderConfig
from mcp_calendar.client import CalendarClient

# Outlook OlItemType constants
_OL_APPOINTMENT_ITEM = 1

# Outlook OlDefaultFolders constants
_OL_FOLDER_CALENDAR = 9
_OL_FOLDER_INBOX = 6

# Outlook OlItemType constants
_OL_MEETING_REQUEST_CLASS = 53

# Outlook OlMeetingResponse constants
_OL_MEETING_ACCEPTED = 3
_OL_MEETING_TENTATIVE = 2
_OL_MEETING_DECLINED = 4

# Outlook OlResponseStatus constants
_OL_RESPONSE_ACCEPTED = 3
_OL_RESPONSE_TENTATIVE = 2
_OL_RESPONSE_DECLINED = 4

# Outlook OlBusyStatus constants
_OL_FREE = 0
_OL_TENTATIVE = 1
_OL_BUSY = 2
_OL_OUT_OF_OFFICE = 3

# Outlook OlRecurrenceState constants
_OL_NOT_RECURRING = 0

# Outlook OlImportance constants
_OL_IMPORTANCE_NORMAL = 1


def _parse_quick_add(text: str) -> tuple[str, datetime, datetime]:
    """Parse a quick-add text string into (summary, start_dt, end_dt).

    Supports basic patterns:
      - "Meeting tomorrow 2pm"
      - "Lunch at noon"
      - "Call at 3:30pm"

    Falls back to a 1-hour event starting now if time parsing fails.
    """
    now = datetime.now()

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

    summary = text.strip()
    return summary, start, end


def _iso_to_datetime(iso_str: str) -> datetime:
    """Convert an ISO format string to a datetime object."""
    clean = iso_str.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(clean)
    except ValueError:
        # Attempt manual parse for common formats
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S%z"):
            try:
                return datetime.strptime(iso_str, fmt)
            except ValueError:
                continue
        raise ValueError(f"Cannot parse datetime: {iso_str}")


def _datetime_to_iso(dt) -> str:
    """Convert a COM datetime or Python datetime to ISO format string."""
    if dt is None:
        return ""
    if isinstance(dt, str):
        return dt
    try:
        # COM dates come as pywintypes.datetime or similar
        return dt.isoformat()
    except AttributeError:
        return str(dt)


def _appointment_to_dict(item, calendar_id: str = "") -> dict:
    """Convert an Outlook AppointmentItem to a dict matching Event model shape."""
    try:
        entry_id = str(item.EntryID)
    except Exception:
        entry_id = ""

    try:
        subject = str(item.Subject or "")
    except Exception:
        subject = ""

    try:
        body = str(item.Body or "")
    except Exception:
        body = ""

    try:
        location = str(item.Location or "")
    except Exception:
        location = ""

    try:
        start = _datetime_to_iso(item.Start)
    except Exception:
        start = ""

    try:
        end = _datetime_to_iso(item.End)
    except Exception:
        end = ""

    try:
        all_day = bool(item.AllDayEvent)
    except Exception:
        all_day = False

    try:
        is_recurring = item.IsRecurring
    except Exception:
        is_recurring = False

    try:
        status_val = item.BusyStatus
        status_map = {
            _OL_FREE: "free",
            _OL_TENTATIVE: "tentative",
            _OL_BUSY: "busy",
            _OL_OUT_OF_OFFICE: "outOfOffice",
        }
        status = status_map.get(status_val, "busy")
    except Exception:
        status = ""

    try:
        organizer = str(item.Organizer or "")
    except Exception:
        organizer = ""

    # Extract attendees
    attendees: list[str] = []
    try:
        recipients = item.Recipients
        for i in range(1, recipients.Count + 1):
            recip = recipients.Item(i)
            addr = str(recip.Address or recip.Name or "")
            if addr:
                attendees.append(addr)
    except Exception:
        pass

    # Extract reminders
    reminders: list[str] = []
    try:
        if item.ReminderSet:
            minutes = item.ReminderMinutesBeforeStart
            reminders.append(f"{minutes} minutes before")
    except Exception:
        pass

    try:
        created = _datetime_to_iso(item.CreationTime)
    except Exception:
        created = ""

    try:
        updated = _datetime_to_iso(item.LastModificationTime)
    except Exception:
        updated = ""

    return {
        "id": entry_id,
        "calendar_id": calendar_id,
        "title": subject,
        "description": body,
        "location": location,
        "start": start,
        "end": end,
        "all_day": all_day,
        "recurring": is_recurring,
        "recurrence": [],
        "status": status,
        "organizer": organizer,
        "attendees": attendees,
        "reminders": reminders,
        "html_link": "",
        "created": created,
        "updated": updated,
    }


def _folder_to_dict(folder, primary: bool = False) -> dict:
    """Convert an Outlook MAPIFolder to a dict matching Calendar model shape."""
    try:
        folder_id = str(folder.EntryID)
    except Exception:
        folder_id = ""

    try:
        name = str(folder.Name or "")
    except Exception:
        name = ""

    try:
        description = str(folder.Description or "")
    except Exception:
        description = ""

    return {
        "id": folder_id,
        "name": name,
        "description": description,
        "timezone": "",
        "color": "",
        "primary": primary,
        "access_role": "",
    }


class OutlookCalendarClient(CalendarClient, BaseClient):
    """Outlook Calendar client using pywin32 COM automation."""

    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        import win32com.client

        self._outlook = win32com.client.Dispatch("Outlook.Application")
        self._ns = self._outlook.GetNamespace("MAPI")

    async def close(self) -> None:
        pass  # COM objects are released by garbage collection

    def _get_default_calendar_folder(self):
        """Get the default Calendar folder."""
        return self._ns.GetDefaultFolder(_OL_FOLDER_CALENDAR)

    def _get_calendar_folder(self, calendar_id: str):
        """Find a calendar folder by EntryID.

        Searches the default calendar folder and its subfolders.
        """
        default = self._get_default_calendar_folder()
        if str(default.EntryID) == calendar_id:
            return default
        # Search subfolders
        for i in range(1, default.Folders.Count + 1):
            subfolder = default.Folders.Item(i)
            if str(subfolder.EntryID) == calendar_id:
                return subfolder
        raise ValueError(f"Calendar folder not found: {calendar_id}")

    def _find_item_by_entry_id(self, folder, entry_id: str):
        """Find an appointment item by its EntryID in a folder."""
        items = folder.Items
        for i in range(1, items.Count + 1):
            item = items.Item(i)
            if str(item.EntryID) == entry_id:
                return item
        raise ValueError(f"Event not found: {entry_id}")

    # --- Calendars ---

    async def list_calendars(self) -> list[dict]:
        def _list():
            default = self._get_default_calendar_folder()
            result = [_folder_to_dict(default, primary=True)]
            for i in range(1, default.Folders.Count + 1):
                subfolder = default.Folders.Item(i)
                result.append(_folder_to_dict(subfolder))
            return result

        return await asyncio.to_thread(_list)

    async def get_calendar(self, calendar_id: str) -> dict:
        def _get():
            folder = self._get_calendar_folder(calendar_id)
            return _folder_to_dict(folder)

        return await asyncio.to_thread(_get)

    async def create_calendar(self, name: str, description: str = "") -> dict:
        def _create():
            default = self._get_default_calendar_folder()
            new_folder = default.Folders.Add(name)
            if description:
                try:
                    new_folder.Description = description
                except Exception:
                    pass  # Description property may not be settable on all versions
            return _folder_to_dict(new_folder)

        return await asyncio.to_thread(_create)

    async def update_calendar(self, calendar_id: str, data: dict) -> dict:
        def _update():
            folder = self._get_calendar_folder(calendar_id)
            if "name" in data:
                folder.Name = data["name"]
            if "description" in data:
                try:
                    folder.Description = data["description"]
                except Exception:
                    pass
            return _folder_to_dict(folder)

        return await asyncio.to_thread(_update)

    async def delete_calendar(self, calendar_id: str) -> None:
        def _delete():
            folder = self._get_calendar_folder(calendar_id)
            folder.Delete()

        await asyncio.to_thread(_delete)

    async def clear_calendar(self, calendar_id: str) -> None:
        def _clear():
            folder = self._get_calendar_folder(calendar_id)
            items = folder.Items
            # Delete in reverse order to avoid index shifting
            for i in range(items.Count, 0, -1):
                items.Item(i).Delete()

        await asyncio.to_thread(_clear)

    # --- Events ---

    async def list_events(
        self,
        calendar_id: str,
        time_min: str | None = None,
        time_max: str | None = None,
        max_results: int = 250,
    ) -> list[dict]:
        def _list():
            folder = self._get_calendar_folder(calendar_id)
            items = folder.Items
            items.Sort("[Start]")
            items.IncludeRecurrences = True

            if time_min and time_max:
                start_dt = _iso_to_datetime(time_min)
                end_dt = _iso_to_datetime(time_max)
                restriction = (
                    f"[Start] >= '{start_dt.strftime('%m/%d/%Y %H:%M %p')}' "
                    f"AND [End] <= '{end_dt.strftime('%m/%d/%Y %H:%M %p')}'"
                )
                items = items.Restrict(restriction)
            elif time_min:
                start_dt = _iso_to_datetime(time_min)
                restriction = f"[Start] >= '{start_dt.strftime('%m/%d/%Y %H:%M %p')}'"
                items = items.Restrict(restriction)
            elif time_max:
                end_dt = _iso_to_datetime(time_max)
                restriction = f"[End] <= '{end_dt.strftime('%m/%d/%Y %H:%M %p')}'"
                items = items.Restrict(restriction)

            result: list[dict] = []
            for i in range(1, min(items.Count + 1, max_results + 1)):
                try:
                    item = items.Item(i)
                    result.append(_appointment_to_dict(item, calendar_id))
                except Exception:
                    break  # Iterator exhausted
            return result

        return await asyncio.to_thread(_list)

    async def get_event(self, calendar_id: str, event_id: str) -> dict:
        def _get():
            folder = self._get_calendar_folder(calendar_id)
            item = self._find_item_by_entry_id(folder, event_id)
            return _appointment_to_dict(item, calendar_id)

        return await asyncio.to_thread(_get)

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
        def _create():
            item = self._outlook.CreateItem(_OL_APPOINTMENT_ITEM)
            item.Subject = summary
            item.Start = _iso_to_datetime(start)
            item.End = _iso_to_datetime(end)
            item.AllDayEvent = all_day

            if description:
                item.Body = description
            if location:
                item.Location = location

            if attendees:
                for email in attendees:
                    item.Recipients.Add(email)
                item.MeetingStatus = 1  # olMeeting

            if reminders:
                override = reminders.get("useDefault") is False
                overrides = reminders.get("overrides", [])
                if override and overrides:
                    item.ReminderSet = True
                    # Use the first reminder's minutes
                    item.ReminderMinutesBeforeStart = overrides[0].get("minutes", 15)
                elif override:
                    item.ReminderSet = False

            # Move to the correct calendar folder if not the default
            folder = self._get_calendar_folder(calendar_id)
            item.Save()

            default = self._get_default_calendar_folder()
            if str(folder.EntryID) != str(default.EntryID):
                item.Move(folder)
                # After Move, the item reference changes; re-fetch from folder
                moved_items = folder.Items
                moved_items.Sort("[CreationTime]", True)
                item = moved_items.Item(1)

            return _appointment_to_dict(item, calendar_id)

        return await asyncio.to_thread(_create)

    async def update_event(self, calendar_id: str, event_id: str, data: dict) -> dict:
        def _update():
            folder = self._get_calendar_folder(calendar_id)
            item = self._find_item_by_entry_id(folder, event_id)

            if "title" in data or "summary" in data:
                item.Subject = data.get("title", data.get("summary", ""))
            if "description" in data:
                item.Body = data["description"]
            if "location" in data:
                item.Location = data["location"]
            if "start" in data:
                item.Start = _iso_to_datetime(data["start"])
            if "end" in data:
                item.End = _iso_to_datetime(data["end"])
            if "all_day" in data:
                item.AllDayEvent = bool(data["all_day"])
            if "status" in data:
                status_map = {
                    "free": _OL_FREE,
                    "tentative": _OL_TENTATIVE,
                    "busy": _OL_BUSY,
                    "outOfOffice": _OL_OUT_OF_OFFICE,
                }
                item.BusyStatus = status_map.get(data["status"], _OL_BUSY)
            if "reminders" in data:
                reminders = data["reminders"]
                if isinstance(reminders, dict):
                    overrides = reminders.get("overrides", [])
                    if overrides:
                        item.ReminderSet = True
                        item.ReminderMinutesBeforeStart = overrides[0].get(
                            "minutes", 15
                        )
                    else:
                        item.ReminderSet = False

            item.Save()
            return _appointment_to_dict(item, calendar_id)

        return await asyncio.to_thread(_update)

    async def delete_event(self, calendar_id: str, event_id: str) -> None:
        def _delete():
            folder = self._get_calendar_folder(calendar_id)
            item = self._find_item_by_entry_id(folder, event_id)
            item.Delete()

        await asyncio.to_thread(_delete)

    async def quick_add_event(self, calendar_id: str, text: str) -> dict:
        summary, start_dt, end_dt = _parse_quick_add(text)
        return await self.create_event(
            calendar_id=calendar_id,
            summary=summary,
            start=start_dt.isoformat(),
            end=end_dt.isoformat(),
        )

    async def move_event(
        self, calendar_id: str, event_id: str, destination_calendar_id: str
    ) -> dict:
        def _move():
            source = self._get_calendar_folder(calendar_id)
            dest = self._get_calendar_folder(destination_calendar_id)
            item = self._find_item_by_entry_id(source, event_id)
            moved = item.Move(dest)
            return _appointment_to_dict(moved, destination_calendar_id)

        return await asyncio.to_thread(_move)

    async def list_event_instances(
        self,
        calendar_id: str,
        event_id: str,
        time_min: str | None = None,
        time_max: str | None = None,
    ) -> list[dict]:
        def _list_instances():
            folder = self._get_calendar_folder(calendar_id)
            item = self._find_item_by_entry_id(folder, event_id)

            if not item.IsRecurring:
                return [_appointment_to_dict(item, calendar_id)]

            pattern = item.GetRecurrencePattern()
            instances: list[dict] = []

            if time_min:
                start_dt = _iso_to_datetime(time_min)
            else:
                start_dt = datetime.now()
            if time_max:
                end_dt = _iso_to_datetime(time_max)
            else:
                end_dt = start_dt + timedelta(days=365)

            # Iterate day by day through the range to find occurrences
            current = start_dt
            while current <= end_dt:
                try:
                    occurrence = pattern.GetOccurrence(current)
                    instances.append(
                        _appointment_to_dict(occurrence, calendar_id)
                    )
                except Exception:
                    pass  # No occurrence on this date
                current += timedelta(days=1)

            return instances

        return await asyncio.to_thread(_list_instances)

    async def search_events(self, calendar_id: str, query: str) -> list[dict]:
        def _search():
            folder = self._get_calendar_folder(calendar_id)
            items = folder.Items
            # Restrict by subject or body containing the query
            # Outlook DASL filter for text search
            escaped = query.replace("'", "''")
            restriction = (
                f"@SQL=\"urn:schemas:httpmail:subject\" LIKE '%{escaped}%' "
                f"OR \"urn:schemas:httpmail:textdescription\" LIKE '%{escaped}%'"
            )
            try:
                filtered = items.Restrict(restriction)
                result: list[dict] = []
                for i in range(1, filtered.Count + 1):
                    try:
                        result.append(
                            _appointment_to_dict(filtered.Item(i), calendar_id)
                        )
                    except Exception:
                        break
                return result
            except Exception:
                # Fallback: simple subject filter
                simple_restriction = f"[Subject] = '{escaped}'"
                try:
                    filtered = items.Restrict(simple_restriction)
                    result = []
                    for i in range(1, filtered.Count + 1):
                        try:
                            result.append(
                                _appointment_to_dict(
                                    filtered.Item(i), calendar_id
                                )
                            )
                        except Exception:
                            break
                    return result
                except Exception:
                    return []

        return await asyncio.to_thread(_search)

    # --- RSVP ---

    async def accept_event(self, calendar_id: str, event_id: str) -> dict:
        return await self._respond_to_event(
            calendar_id, event_id, _OL_MEETING_ACCEPTED
        )

    async def decline_event(self, calendar_id: str, event_id: str) -> dict:
        return await self._respond_to_event(
            calendar_id, event_id, _OL_MEETING_DECLINED
        )

    async def tentative_event(self, calendar_id: str, event_id: str) -> dict:
        return await self._respond_to_event(
            calendar_id, event_id, _OL_MEETING_TENTATIVE
        )

    async def _respond_to_event(
        self, calendar_id: str, event_id: str, response_type: int
    ) -> dict:
        def _respond():
            appt = self._find_item_by_entry_id(
                self._get_calendar_folder(calendar_id), event_id
            )

            # Try to find the corresponding meeting request in the inbox.
            # Responding via the inbox item mirrors the Outlook UI behaviour:
            # the inbox item disappears and the calendar is updated atomically.
            inbox_item = None
            try:
                global_id = appt.GlobalAppointmentID
                inbox = self._ns.GetDefaultFolder(_OL_FOLDER_INBOX)
                for i in range(1, inbox.Items.Count + 1):
                    candidate = inbox.Items.Item(i)
                    if (
                        candidate.Class == _OL_MEETING_REQUEST_CLASS
                        and getattr(candidate, "GlobalAppointmentID", None) == global_id
                    ):
                        inbox_item = candidate
                        break
            except Exception:
                pass

            target = inbox_item if inbox_item is not None else appt
            response = target.Respond(response_type, fNoUI=True)
            if response is not None:
                response.Send()
            return _appointment_to_dict(appt, calendar_id)

        return await asyncio.to_thread(_respond)

    # --- Free/Busy ---

    async def get_free_busy(
        self, time_min: str, time_max: str, calendars: list[str] | None = None
    ) -> dict:
        def _freebusy():
            start_dt = _iso_to_datetime(time_min)
            end_dt = _iso_to_datetime(time_max)

            target_ids: list[str] = []
            if calendars:
                target_ids = calendars
            else:
                default = self._get_default_calendar_folder()
                target_ids = [str(default.EntryID)]
                for i in range(1, default.Folders.Count + 1):
                    target_ids.append(str(default.Folders.Item(i).EntryID))

            result: dict[str, list[dict]] = {}
            for cal_id in target_ids:
                try:
                    folder = self._get_calendar_folder(cal_id)
                    items = folder.Items
                    items.Sort("[Start]")
                    items.IncludeRecurrences = True

                    restriction = (
                        f"[Start] >= '{start_dt.strftime('%m/%d/%Y %H:%M %p')}' "
                        f"AND [End] <= '{end_dt.strftime('%m/%d/%Y %H:%M %p')}'"
                    )
                    filtered = items.Restrict(restriction)

                    slots: list[dict] = []
                    for i in range(1, filtered.Count + 1):
                        try:
                            appt = filtered.Item(i)
                            if appt.BusyStatus in (
                                _OL_BUSY,
                                _OL_OUT_OF_OFFICE,
                                _OL_TENTATIVE,
                            ):
                                slots.append(
                                    {
                                        "start": _datetime_to_iso(appt.Start),
                                        "end": _datetime_to_iso(appt.End),
                                    }
                                )
                        except Exception:
                            break
                    result[cal_id] = slots
                except Exception:
                    result[cal_id] = []

            return {"calendars": result}

        return await asyncio.to_thread(_freebusy)

    # --- Sharing / ACL (not supported for Outlook COM) ---

    async def list_calendar_acl(self, calendar_id: str) -> list[dict]:
        return []

    async def create_calendar_acl(
        self, calendar_id: str, scope_type: str, scope_value: str, role: str
    ) -> dict:
        raise NotImplementedError(
            "ACL management is not supported via Outlook COM automation."
        )

    async def delete_calendar_acl(self, calendar_id: str, rule_id: str) -> None:
        raise NotImplementedError(
            "ACL management is not supported via Outlook COM automation."
        )

    # --- Reminders / Notifications ---

    async def list_reminders(self, calendar_id: str) -> list[dict]:
        return [{"method": "popup", "minutes": 15}]

    async def update_default_reminders(
        self, calendar_id: str, reminders: list[dict]
    ) -> dict:
        # No-op: Outlook reminders are per-item, not per-calendar defaults
        return {"reminders": reminders}

    # --- Settings ---

    async def get_settings(self) -> dict:
        return {}

    async def get_colors(self) -> dict:
        return {}
