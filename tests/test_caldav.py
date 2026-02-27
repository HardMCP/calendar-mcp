"""Tests for CalDAV provider."""

import sys

import pytest
from unittest.mock import MagicMock, patch

from hardmcp.config import ProviderConfig
from tests.conftest import TEST_CALDAV_PASSWORD, TEST_CALDAV_URL, TEST_CALDAV_USERNAME


# --- Sample iCalendar data ---

SAMPLE_VEVENT = (
    "BEGIN:VCALENDAR\r\n"
    "VERSION:2.0\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:evt-uid-001\r\n"
    "SUMMARY:Sprint Planning\r\n"
    "DESCRIPTION:Plan the next sprint\r\n"
    "LOCATION:Room 42\r\n"
    "DTSTART:20260301T100000Z\r\n"
    "DTEND:20260301T110000Z\r\n"
    "STATUS:CONFIRMED\r\n"
    "ORGANIZER:mailto:lead@example.com\r\n"
    "ATTENDEE;RSVP=TRUE:mailto:dev@example.com\r\n"
    "DTSTAMP:20260225T120000Z\r\n"
    "END:VEVENT\r\n"
    "END:VCALENDAR"
)

SAMPLE_ALL_DAY_VEVENT = (
    "BEGIN:VCALENDAR\r\n"
    "VERSION:2.0\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:evt-uid-002\r\n"
    "SUMMARY:Team Offsite\r\n"
    "DTSTART;VALUE=DATE:20260315\r\n"
    "DTEND;VALUE=DATE:20260316\r\n"
    "DTSTAMP:20260225T120000Z\r\n"
    "END:VEVENT\r\n"
    "END:VCALENDAR"
)

SAMPLE_RECURRING_VEVENT = (
    "BEGIN:VCALENDAR\r\n"
    "VERSION:2.0\r\n"
    "BEGIN:VEVENT\r\n"
    "UID:evt-uid-003\r\n"
    "SUMMARY:Daily Standup\r\n"
    "DTSTART:20260301T090000Z\r\n"
    "DTEND:20260301T091500Z\r\n"
    "RRULE:FREQ=DAILY;COUNT=5\r\n"
    "DTSTAMP:20260225T120000Z\r\n"
    "END:VEVENT\r\n"
    "END:VCALENDAR"
)


def _make_mock_event(ical_data: str, url: str = "https://caldav.example.com/event/1") -> MagicMock:
    """Create a mock caldav event object."""
    event = MagicMock()
    event.data = ical_data
    event.url = url
    return event


def _make_mock_calendar(
    name: str = "Test Calendar",
    url: str = "https://caldav.example.com/cal/1",
    events: list | None = None,
) -> MagicMock:
    """Create a mock caldav calendar object."""
    cal = MagicMock()
    cal.name = name
    cal.url = url
    cal.props = {}
    cal.events.return_value = events or []
    return cal


class TestCalDAVClient:
    """Tests for CalDAVClient using mocked caldav library."""

    @pytest.fixture
    def mock_dav(self):
        """Mock the caldav library so that ``import caldav`` returns a mock."""
        mock_lib = MagicMock()
        dav_client = MagicMock()
        mock_lib.DAVClient.return_value = dav_client
        with patch.dict("sys.modules", {"caldav": mock_lib}):
            yield dav_client

    @pytest.fixture
    def client(self, mock_dav):
        """Create a CalDAVClient with mocked caldav library."""
        from mcp_calendar.providers.caldav import CalDAVClient

        config = ProviderConfig(
            provider_type="caldav",
            base_url=TEST_CALDAV_URL,
            token=TEST_CALDAV_PASSWORD,
            extra={
                "username": TEST_CALDAV_USERNAME,
                "password": TEST_CALDAV_PASSWORD,
            },
        )
        c = CalDAVClient(config)
        c._dav = mock_dav
        return c

    def _setup_principal(self, mock_dav, calendars):
        """Configure the principal mock to return given calendars."""
        principal = MagicMock()
        principal.calendars.return_value = calendars
        mock_dav.principal.return_value = principal
        return principal

    # --- Calendars ---

    @pytest.mark.asyncio
    async def test_list_calendars(self, client, mock_dav):
        cal1 = _make_mock_calendar("Personal", "https://caldav.example.com/cal/1")
        cal2 = _make_mock_calendar("Work", "https://caldav.example.com/cal/2")
        self._setup_principal(mock_dav, [cal1, cal2])

        result = await client.list_calendars()
        assert len(result) == 2
        assert result[0]["name"] == "Personal"
        assert result[0]["primary"] is True
        assert result[1]["name"] == "Work"
        assert result[1]["primary"] is False

    @pytest.mark.asyncio
    async def test_get_calendar(self, client, mock_dav):
        cal = _make_mock_calendar("Personal", "https://caldav.example.com/cal/1")
        self._setup_principal(mock_dav, [cal])

        result = await client.get_calendar("https://caldav.example.com/cal/1")
        assert result["name"] == "Personal"
        assert result["id"] == "https://caldav.example.com/cal/1"

    @pytest.mark.asyncio
    async def test_get_calendar_not_found(self, client, mock_dav):
        self._setup_principal(mock_dav, [])

        with pytest.raises(ValueError, match="Calendar not found"):
            await client.get_calendar("https://caldav.example.com/cal/missing")

    @pytest.mark.asyncio
    async def test_create_calendar(self, client, mock_dav):
        new_cal = _make_mock_calendar("New Cal", "https://caldav.example.com/cal/new")
        principal = self._setup_principal(mock_dav, [])
        principal.make_calendar.return_value = new_cal

        result = await client.create_calendar("New Cal")
        assert result["name"] == "New Cal"

    @pytest.mark.asyncio
    async def test_delete_calendar(self, client, mock_dav):
        cal = _make_mock_calendar("Trash", "https://caldav.example.com/cal/1")
        self._setup_principal(mock_dav, [cal])

        await client.delete_calendar("https://caldav.example.com/cal/1")
        cal.delete.assert_called_once()

    @pytest.mark.asyncio
    async def test_clear_calendar(self, client, mock_dav):
        event1 = _make_mock_event(SAMPLE_VEVENT)
        event2 = _make_mock_event(SAMPLE_ALL_DAY_VEVENT)
        cal = _make_mock_calendar("Work", "https://caldav.example.com/cal/1", events=[event1, event2])
        self._setup_principal(mock_dav, [cal])

        await client.clear_calendar("https://caldav.example.com/cal/1")
        assert event1.delete.called
        assert event2.delete.called

    # --- Events ---

    @pytest.mark.asyncio
    async def test_list_events(self, client, mock_dav):
        event = _make_mock_event(SAMPLE_VEVENT)
        cal = _make_mock_calendar("Work", "https://caldav.example.com/cal/1", events=[event])
        self._setup_principal(mock_dav, [cal])

        result = await client.list_events("https://caldav.example.com/cal/1")
        assert len(result) == 1
        assert result[0]["title"] == "Sprint Planning"

    @pytest.mark.asyncio
    async def test_list_events_with_time_range(self, client, mock_dav):
        event = _make_mock_event(SAMPLE_VEVENT)
        cal = _make_mock_calendar("Work", "https://caldav.example.com/cal/1")
        cal.date_search.return_value = [event]
        self._setup_principal(mock_dav, [cal])

        result = await client.list_events(
            "https://caldav.example.com/cal/1",
            time_min="2026-03-01T00:00:00Z",
            time_max="2026-03-02T00:00:00Z",
        )
        assert len(result) == 1

    @pytest.mark.asyncio
    async def test_get_event(self, client, mock_dav):
        event = _make_mock_event(SAMPLE_VEVENT, url="https://caldav.example.com/event/1")
        cal = _make_mock_calendar("Work", "https://caldav.example.com/cal/1")
        cal.event_by_url.return_value = event
        self._setup_principal(mock_dav, [cal])

        result = await client.get_event(
            "https://caldav.example.com/cal/1",
            "https://caldav.example.com/event/1",
        )
        assert result["title"] == "Sprint Planning"
        assert result["location"] == "Room 42"

    @pytest.mark.asyncio
    async def test_get_event_fallback_search(self, client, mock_dav):
        """When event_by_url fails, fall back to searching by URL."""
        event = _make_mock_event(SAMPLE_VEVENT, url="https://caldav.example.com/event/1")
        cal = _make_mock_calendar("Work", "https://caldav.example.com/cal/1", events=[event])
        cal.event_by_url.side_effect = Exception("Not found via URL")
        self._setup_principal(mock_dav, [cal])

        result = await client.get_event(
            "https://caldav.example.com/cal/1",
            "https://caldav.example.com/event/1",
        )
        assert result["title"] == "Sprint Planning"

    @pytest.mark.asyncio
    async def test_create_event(self, client, mock_dav):
        saved_event = _make_mock_event(SAMPLE_VEVENT, url="https://caldav.example.com/event/new")
        cal = _make_mock_calendar("Work", "https://caldav.example.com/cal/1")
        cal.save_event.return_value = saved_event
        self._setup_principal(mock_dav, [cal])

        result = await client.create_event(
            "https://caldav.example.com/cal/1",
            summary="Sprint Planning",
            start="2026-03-01T10:00:00Z",
            end="2026-03-01T11:00:00Z",
            description="Plan the next sprint",
            location="Room 42",
        )
        assert result["title"] == "Sprint Planning"

    @pytest.mark.asyncio
    async def test_create_event_all_day(self, client, mock_dav):
        saved = _make_mock_event(SAMPLE_ALL_DAY_VEVENT)
        cal = _make_mock_calendar("Work", "https://caldav.example.com/cal/1")
        cal.save_event.return_value = saved
        self._setup_principal(mock_dav, [cal])

        result = await client.create_event(
            "https://caldav.example.com/cal/1",
            summary="Team Offsite",
            start="2026-03-15",
            end="2026-03-16",
            all_day=True,
        )
        assert result["all_day"] is True

    @pytest.mark.asyncio
    async def test_delete_event(self, client, mock_dav):
        event = _make_mock_event(SAMPLE_VEVENT, url="https://caldav.example.com/event/1")
        cal = _make_mock_calendar("Work", "https://caldav.example.com/cal/1")
        cal.event_by_url.return_value = event
        self._setup_principal(mock_dav, [cal])

        await client.delete_event(
            "https://caldav.example.com/cal/1",
            "https://caldav.example.com/event/1",
        )
        event.delete.assert_called_once()

    @pytest.mark.asyncio
    async def test_quick_add_event(self, client, mock_dav):
        saved = _make_mock_event(SAMPLE_VEVENT)
        cal = _make_mock_calendar("Work", "https://caldav.example.com/cal/1")
        cal.save_event.return_value = saved
        self._setup_principal(mock_dav, [cal])

        result = await client.quick_add_event(
            "https://caldav.example.com/cal/1",
            "Meeting tomorrow 2pm",
        )
        # quick_add creates an event using create_event internally
        assert result["title"] is not None

    @pytest.mark.asyncio
    async def test_search_events(self, client, mock_dav):
        event = _make_mock_event(SAMPLE_VEVENT)
        cal = _make_mock_calendar("Work", "https://caldav.example.com/cal/1")
        cal.search.return_value = [event]
        self._setup_principal(mock_dav, [cal])

        result = await client.search_events(
            "https://caldav.example.com/cal/1", "Sprint"
        )
        assert len(result) == 1
        assert result[0]["title"] == "Sprint Planning"

    @pytest.mark.asyncio
    async def test_search_events_fallback(self, client, mock_dav):
        """When caldav search() fails, fall back to client-side filtering."""
        event = _make_mock_event(SAMPLE_VEVENT)
        cal = _make_mock_calendar("Work", "https://caldav.example.com/cal/1", events=[event])
        cal.search.side_effect = Exception("Search not supported")
        self._setup_principal(mock_dav, [cal])

        result = await client.search_events(
            "https://caldav.example.com/cal/1", "Sprint"
        )
        assert len(result) == 1

    # --- RSVP ---

    @pytest.mark.asyncio
    async def test_accept_event(self, client, mock_dav):
        event = _make_mock_event(SAMPLE_VEVENT)
        cal = _make_mock_calendar("Work", "https://caldav.example.com/cal/1")
        cal.event_by_url.return_value = event
        self._setup_principal(mock_dav, [cal])

        result = await client.accept_event(
            "https://caldav.example.com/cal/1",
            "https://caldav.example.com/event/1",
        )
        assert result["title"] == "Sprint Planning"
        event.save.assert_called_once()

    @pytest.mark.asyncio
    async def test_decline_event(self, client, mock_dav):
        event = _make_mock_event(SAMPLE_VEVENT)
        cal = _make_mock_calendar("Work", "https://caldav.example.com/cal/1")
        cal.event_by_url.return_value = event
        self._setup_principal(mock_dav, [cal])

        result = await client.decline_event(
            "https://caldav.example.com/cal/1",
            "https://caldav.example.com/event/1",
        )
        assert result is not None
        event.save.assert_called_once()

    # --- Sharing / ACL (not supported) ---

    @pytest.mark.asyncio
    async def test_list_calendar_acl_returns_empty(self, client, mock_dav):
        result = await client.list_calendar_acl("https://caldav.example.com/cal/1")
        assert result == []

    @pytest.mark.asyncio
    async def test_create_calendar_acl_not_supported(self, client, mock_dav):
        with pytest.raises(NotImplementedError, match="vendor-specific"):
            await client.create_calendar_acl(
                "https://caldav.example.com/cal/1", "user", "user@example.com", "writer"
            )

    @pytest.mark.asyncio
    async def test_delete_calendar_acl_not_supported(self, client, mock_dav):
        with pytest.raises(NotImplementedError, match="vendor-specific"):
            await client.delete_calendar_acl(
                "https://caldav.example.com/cal/1", "rule-1"
            )

    # --- Settings ---

    @pytest.mark.asyncio
    async def test_get_settings_returns_empty(self, client, mock_dav):
        result = await client.get_settings()
        assert result == {}

    @pytest.mark.asyncio
    async def test_get_colors_returns_empty(self, client, mock_dav):
        result = await client.get_colors()
        assert result == {}

    @pytest.mark.asyncio
    async def test_list_reminders_default(self, client, mock_dav):
        result = await client.list_reminders("https://caldav.example.com/cal/1")
        assert len(result) == 1
        assert result[0]["method"] == "display"
        assert result[0]["minutes"] == 15


class TestCalDAVHelpers:
    """Tests for CalDAV module-level helper functions."""

    def test_to_ical_dt_iso(self):
        from mcp_calendar.providers.caldav import _to_ical_dt

        assert _to_ical_dt("2026-03-01T10:00:00Z") == "20260301T100000Z"

    def test_to_ical_dt_already_ical(self):
        from mcp_calendar.providers.caldav import _to_ical_dt

        assert _to_ical_dt("20260301T100000Z") == "20260301T100000Z"

    def test_ical_escape(self):
        from mcp_calendar.providers.caldav import _ical_escape

        assert _ical_escape("Hello, World;") == "Hello\\, World\\;"

    def test_ical_unescape(self):
        from mcp_calendar.providers.caldav import _ical_unescape

        assert _ical_unescape("Hello\\, World\\;") == "Hello, World;"

    def test_parse_ical_dt_date(self):
        from mcp_calendar.providers.caldav import _parse_ical_dt

        assert _parse_ical_dt("20260315") == "2026-03-15"

    def test_vevent_to_dict(self):
        from mcp_calendar.providers.caldav import _vevent_to_dict

        event = MagicMock()
        event.data = SAMPLE_VEVENT
        event.url = "https://caldav.example.com/event/1"
        result = _vevent_to_dict(event, "cal-1")
        assert result["title"] == "Sprint Planning"
        assert result["description"] == "Plan the next sprint"
        assert result["location"] == "Room 42"
        assert result["calendar_id"] == "cal-1"
        assert result["organizer"] == "lead@example.com"
        assert "dev@example.com" in result["attendees"]

    def test_vevent_to_dict_all_day(self):
        from mcp_calendar.providers.caldav import _vevent_to_dict

        event = MagicMock()
        event.data = SAMPLE_ALL_DAY_VEVENT
        event.url = "https://caldav.example.com/event/2"
        result = _vevent_to_dict(event, "cal-1")
        assert result["title"] == "Team Offsite"
        assert result["all_day"] is True

    def test_vevent_to_dict_recurring(self):
        from mcp_calendar.providers.caldav import _vevent_to_dict

        event = MagicMock()
        event.data = SAMPLE_RECURRING_VEVENT
        event.url = "https://caldav.example.com/event/3"
        result = _vevent_to_dict(event, "cal-1")
        assert result["recurring"] is True
        assert len(result["recurrence"]) == 1
        assert "FREQ=DAILY" in result["recurrence"][0]
