"""Tests for Outlook Calendar provider."""

import sys

import pytest
from datetime import datetime
from unittest.mock import MagicMock, patch

from hardmcp.config import ProviderConfig


def _make_mock_appointment(
    entry_id: str = "entry-001",
    subject: str = "Test Meeting",
    body: str = "Meeting notes",
    location: str = "Room A",
    start: datetime | None = None,
    end: datetime | None = None,
    all_day: bool = False,
    is_recurring: bool = False,
    busy_status: int = 2,
    organizer: str = "boss@example.com",
) -> MagicMock:
    """Create a mock Outlook AppointmentItem."""
    item = MagicMock()
    item.EntryID = entry_id
    item.Subject = subject
    item.Body = body
    item.Location = location
    item.Start = start or datetime(2026, 3, 1, 10, 0)
    item.End = end or datetime(2026, 3, 1, 11, 0)
    item.AllDayEvent = all_day
    item.IsRecurring = is_recurring
    item.BusyStatus = busy_status
    item.Organizer = organizer
    item.ReminderSet = True
    item.ReminderMinutesBeforeStart = 15
    item.CreationTime = datetime(2026, 2, 20, 12, 0)
    item.LastModificationTime = datetime(2026, 2, 25, 8, 0)

    # Mock Recipients
    recipients = MagicMock()
    recipients.Count = 0
    item.Recipients = recipients

    return item


def _make_mock_folder(
    entry_id: str = "folder-001",
    name: str = "Calendar",
    description: str = "",
    items: list | None = None,
    subfolders: list | None = None,
) -> MagicMock:
    """Create a mock Outlook MAPIFolder."""
    folder = MagicMock()
    folder.EntryID = entry_id
    folder.Name = name
    folder.Description = description

    # Mock Items collection
    mock_items = MagicMock()
    item_list = items or []
    mock_items.Count = len(item_list)
    mock_items.Item.side_effect = lambda i: item_list[i - 1] if 1 <= i <= len(item_list) else None

    folder.Items = mock_items

    # Mock Folders collection
    subfolder_list = subfolders or []
    folders = MagicMock()
    folders.Count = len(subfolder_list)
    folders.Item.side_effect = lambda i: subfolder_list[i - 1] if 1 <= i <= len(subfolder_list) else None
    folder.Folders = folders

    return folder


class TestOutlookCalendarClient:
    """Tests for OutlookCalendarClient using mocked win32com."""

    @pytest.fixture
    def mock_outlook(self):
        """Mock win32com.client so that ``import win32com.client`` works."""
        mock_win32 = MagicMock()
        outlook_app = MagicMock()
        mock_win32.client.Dispatch.return_value = outlook_app
        namespace = MagicMock()
        outlook_app.GetNamespace.return_value = namespace
        with patch.dict("sys.modules", {"win32com": mock_win32, "win32com.client": mock_win32.client}):
            yield outlook_app, namespace

    @pytest.fixture
    def client(self, mock_outlook):
        """Create an OutlookCalendarClient with mocked COM."""
        from mcp_calendar.providers.outlook import OutlookCalendarClient

        config = ProviderConfig(provider_type="outlook", token="unused")
        c = OutlookCalendarClient(config)
        c._outlook, c._ns = mock_outlook
        return c

    def _setup_default_calendar(self, client, folder):
        """Configure the namespace to return the given folder as default calendar."""
        client._ns.GetDefaultFolder.return_value = folder

    # --- Calendars ---

    @pytest.mark.asyncio
    async def test_list_calendars(self, client, mock_outlook):
        subfolder = _make_mock_folder("folder-002", "Work Calendar")
        default = _make_mock_folder("folder-001", "Calendar", subfolders=[subfolder])
        self._setup_default_calendar(client, default)

        result = await client.list_calendars()
        assert len(result) == 2
        assert result[0]["name"] == "Calendar"
        assert result[0]["primary"] is True
        assert result[1]["name"] == "Work Calendar"

    @pytest.mark.asyncio
    async def test_get_calendar(self, client, mock_outlook):
        default = _make_mock_folder("folder-001", "Calendar")
        self._setup_default_calendar(client, default)

        result = await client.get_calendar("folder-001")
        assert result["name"] == "Calendar"
        assert result["id"] == "folder-001"

    @pytest.mark.asyncio
    async def test_get_calendar_subfolder(self, client, mock_outlook):
        subfolder = _make_mock_folder("folder-002", "Work")
        default = _make_mock_folder("folder-001", "Calendar", subfolders=[subfolder])
        self._setup_default_calendar(client, default)

        result = await client.get_calendar("folder-002")
        assert result["name"] == "Work"

    @pytest.mark.asyncio
    async def test_get_calendar_not_found(self, client, mock_outlook):
        default = _make_mock_folder("folder-001", "Calendar")
        self._setup_default_calendar(client, default)

        with pytest.raises(ValueError, match="Calendar folder not found"):
            await client.get_calendar("nonexistent")

    @pytest.mark.asyncio
    async def test_create_calendar(self, client, mock_outlook):
        new_folder = _make_mock_folder("folder-new", "Project Calendar")
        default = _make_mock_folder("folder-001", "Calendar")
        default.Folders.Add.return_value = new_folder
        self._setup_default_calendar(client, default)

        result = await client.create_calendar("Project Calendar", "Track project events")
        assert result["name"] == "Project Calendar"
        default.Folders.Add.assert_called_once_with("Project Calendar")

    @pytest.mark.asyncio
    async def test_delete_calendar(self, client, mock_outlook):
        subfolder = _make_mock_folder("folder-002", "Old Calendar")
        default = _make_mock_folder("folder-001", "Calendar", subfolders=[subfolder])
        self._setup_default_calendar(client, default)

        await client.delete_calendar("folder-002")
        subfolder.Delete.assert_called_once()

    @pytest.mark.asyncio
    async def test_clear_calendar(self, client, mock_outlook):
        appt1 = _make_mock_appointment("entry-001", "Meeting 1")
        appt2 = _make_mock_appointment("entry-002", "Meeting 2")
        default = _make_mock_folder("folder-001", "Calendar", items=[appt1, appt2])
        self._setup_default_calendar(client, default)

        await client.clear_calendar("folder-001")
        # Items are deleted in reverse order
        assert default.Items.Item(2).Delete.called or default.Items.Item(1).Delete.called

    # --- Events ---

    @pytest.mark.asyncio
    async def test_list_events(self, client, mock_outlook):
        appt = _make_mock_appointment("entry-001", "Team Sync")
        default = _make_mock_folder("folder-001", "Calendar", items=[appt])
        self._setup_default_calendar(client, default)

        result = await client.list_events("folder-001")
        assert len(result) == 1
        assert result[0]["title"] == "Team Sync"
        assert result[0]["id"] == "entry-001"

    @pytest.mark.asyncio
    async def test_get_event(self, client, mock_outlook):
        appt = _make_mock_appointment("entry-001", "One-on-One")
        default = _make_mock_folder("folder-001", "Calendar", items=[appt])
        self._setup_default_calendar(client, default)

        result = await client.get_event("folder-001", "entry-001")
        assert result["title"] == "One-on-One"
        assert result["location"] == "Room A"

    @pytest.mark.asyncio
    async def test_get_event_not_found(self, client, mock_outlook):
        default = _make_mock_folder("folder-001", "Calendar", items=[])
        self._setup_default_calendar(client, default)

        with pytest.raises(ValueError, match="Event not found"):
            await client.get_event("folder-001", "nonexistent-entry")

    @pytest.mark.asyncio
    async def test_create_event(self, client, mock_outlook):
        created_item = _make_mock_appointment("entry-new", "New Event")
        client._outlook.CreateItem.return_value = created_item
        default = _make_mock_folder("folder-001", "Calendar")
        self._setup_default_calendar(client, default)

        result = await client.create_event(
            "folder-001",
            summary="New Event",
            start="2026-03-05T09:00:00",
            end="2026-03-05T10:00:00",
            description="Project kickoff",
            location="Board Room",
        )
        assert result["title"] == "New Event"
        created_item.Save.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_event_with_attendees(self, client, mock_outlook):
        created_item = _make_mock_appointment("entry-new", "Group Call")
        client._outlook.CreateItem.return_value = created_item
        default = _make_mock_folder("folder-001", "Calendar")
        self._setup_default_calendar(client, default)

        result = await client.create_event(
            "folder-001",
            summary="Group Call",
            start="2026-03-10T14:00:00",
            end="2026-03-10T15:00:00",
            attendees=["alice@example.com", "bob@example.com"],
        )
        assert result["title"] == "Group Call"
        assert created_item.Recipients.Add.call_count == 2

    @pytest.mark.asyncio
    async def test_update_event(self, client, mock_outlook):
        appt = _make_mock_appointment("entry-001", "Old Title")
        default = _make_mock_folder("folder-001", "Calendar", items=[appt])
        self._setup_default_calendar(client, default)

        result = await client.update_event("folder-001", "entry-001", {"title": "New Title"})
        appt.Save.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_event(self, client, mock_outlook):
        appt = _make_mock_appointment("entry-001", "Cancel Me")
        default = _make_mock_folder("folder-001", "Calendar", items=[appt])
        self._setup_default_calendar(client, default)

        await client.delete_event("folder-001", "entry-001")
        appt.Delete.assert_called_once()

    @pytest.mark.asyncio
    async def test_quick_add_event(self, client, mock_outlook):
        created = _make_mock_appointment("entry-quick", "Meeting tomorrow 2pm")
        client._outlook.CreateItem.return_value = created
        default = _make_mock_folder("folder-001", "Calendar")
        self._setup_default_calendar(client, default)

        result = await client.quick_add_event("folder-001", "Meeting tomorrow 2pm")
        assert result["title"] == "Meeting tomorrow 2pm"

    @pytest.mark.asyncio
    async def test_move_event(self, client, mock_outlook):
        appt = _make_mock_appointment("entry-001", "Movable Event")
        moved_item = _make_mock_appointment("entry-001-moved", "Movable Event")
        appt.Move.return_value = moved_item

        source = _make_mock_folder("folder-001", "Source", items=[appt])
        dest = _make_mock_folder("folder-002", "Destination")
        default = _make_mock_folder("folder-001", "Calendar", subfolders=[dest])
        # Override: make source the default, dest a subfolder
        client._ns.GetDefaultFolder.return_value = source
        source.Folders.Count = 1
        source.Folders.Item.side_effect = lambda i: dest if i == 1 else None

        result = await client.move_event("folder-001", "entry-001", "folder-002")
        assert result["title"] == "Movable Event"
        appt.Move.assert_called_once_with(dest)

    # --- RSVP ---

    @pytest.mark.asyncio
    async def test_accept_event(self, client, mock_outlook):
        appt = _make_mock_appointment("entry-001", "Invitation")
        appt.Respond.return_value = MagicMock()
        default = _make_mock_folder("folder-001", "Calendar", items=[appt])
        self._setup_default_calendar(client, default)

        result = await client.accept_event("folder-001", "entry-001")
        appt.Respond.assert_called_once()
        assert result["title"] == "Invitation"

    @pytest.mark.asyncio
    async def test_decline_event(self, client, mock_outlook):
        appt = _make_mock_appointment("entry-001", "Invitation")
        appt.Respond.return_value = MagicMock()
        default = _make_mock_folder("folder-001", "Calendar", items=[appt])
        self._setup_default_calendar(client, default)

        result = await client.decline_event("folder-001", "entry-001")
        appt.Respond.assert_called_once()

    @pytest.mark.asyncio
    async def test_tentative_event(self, client, mock_outlook):
        appt = _make_mock_appointment("entry-001", "Invitation")
        appt.Respond.return_value = MagicMock()
        default = _make_mock_folder("folder-001", "Calendar", items=[appt])
        self._setup_default_calendar(client, default)

        result = await client.tentative_event("folder-001", "entry-001")
        appt.Respond.assert_called_once()

    # --- Sharing / ACL (not supported) ---

    @pytest.mark.asyncio
    async def test_list_calendar_acl_returns_empty(self, client, mock_outlook):
        result = await client.list_calendar_acl("folder-001")
        assert result == []

    @pytest.mark.asyncio
    async def test_create_calendar_acl_not_supported(self, client, mock_outlook):
        with pytest.raises(NotImplementedError, match="not supported"):
            await client.create_calendar_acl("folder-001", "user", "user@example.com", "writer")

    @pytest.mark.asyncio
    async def test_delete_calendar_acl_not_supported(self, client, mock_outlook):
        with pytest.raises(NotImplementedError, match="not supported"):
            await client.delete_calendar_acl("folder-001", "rule-1")

    # --- Settings ---

    @pytest.mark.asyncio
    async def test_get_settings_returns_empty(self, client, mock_outlook):
        result = await client.get_settings()
        assert result == {}

    @pytest.mark.asyncio
    async def test_get_colors_returns_empty(self, client, mock_outlook):
        result = await client.get_colors()
        assert result == {}

    @pytest.mark.asyncio
    async def test_list_reminders_default(self, client, mock_outlook):
        result = await client.list_reminders("folder-001")
        assert len(result) == 1
        assert result[0]["method"] == "popup"
        assert result[0]["minutes"] == 15


class TestOutlookHelpers:
    """Tests for Outlook module-level helper functions."""

    def test_iso_to_datetime(self):
        from mcp_calendar.providers.outlook import _iso_to_datetime

        dt = _iso_to_datetime("2026-03-01T10:00:00")
        assert dt.year == 2026
        assert dt.month == 3
        assert dt.hour == 10

    def test_iso_to_datetime_with_z(self):
        from mcp_calendar.providers.outlook import _iso_to_datetime

        dt = _iso_to_datetime("2026-03-01T10:00:00Z")
        assert dt.year == 2026

    def test_datetime_to_iso(self):
        from mcp_calendar.providers.outlook import _datetime_to_iso

        dt = datetime(2026, 3, 1, 10, 0)
        result = _datetime_to_iso(dt)
        assert "2026-03-01" in result
        assert "10:00" in result

    def test_datetime_to_iso_none(self):
        from mcp_calendar.providers.outlook import _datetime_to_iso

        assert _datetime_to_iso(None) == ""

    def test_parse_quick_add_with_time(self):
        from mcp_calendar.providers.outlook import _parse_quick_add

        summary, start, end = _parse_quick_add("Lunch at 12pm")
        assert summary == "Lunch at 12pm"
        assert start.hour == 12

    def test_parse_quick_add_tomorrow(self):
        from mcp_calendar.providers.outlook import _parse_quick_add

        summary, start, end = _parse_quick_add("Meeting tomorrow 3pm")
        assert "tomorrow" in summary.lower()

    def test_appointment_to_dict(self):
        from mcp_calendar.providers.outlook import _appointment_to_dict

        appt = _make_mock_appointment(
            entry_id="e1",
            subject="Stand-up",
            body="Daily stand-up",
            location="Zoom",
        )
        result = _appointment_to_dict(appt, "cal-1")
        assert result["id"] == "e1"
        assert result["title"] == "Stand-up"
        assert result["description"] == "Daily stand-up"
        assert result["location"] == "Zoom"
        assert result["calendar_id"] == "cal-1"

    def test_folder_to_dict(self):
        from mcp_calendar.providers.outlook import _folder_to_dict

        folder = _make_mock_folder("f1", "Personal Calendar", "My personal stuff")
        result = _folder_to_dict(folder, primary=True)
        assert result["id"] == "f1"
        assert result["name"] == "Personal Calendar"
        assert result["primary"] is True
