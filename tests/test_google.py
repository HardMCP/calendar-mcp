"""Tests for Google Calendar provider."""

import pytest
from unittest.mock import MagicMock, patch

from hardmcp.config import ProviderConfig
from tests.conftest import (
    SAMPLE_ACL_RULES,
    SAMPLE_CALENDARS,
    SAMPLE_COLORS,
    SAMPLE_EVENTS,
    SAMPLE_FREE_BUSY,
    SAMPLE_SETTINGS,
    TEST_CLIENT_ID,
    TEST_CLIENT_SECRET,
    TEST_REFRESH_TOKEN,
    TEST_TOKEN,
)


class TestGoogleCalendarClient:
    """Tests for GoogleCalendarClient using mocked Google API service."""

    @pytest.fixture
    def mock_service(self):
        """Mock the Google Calendar API service returned by build()."""
        with patch("googleapiclient.discovery.build") as mock_build:
            service = MagicMock()
            mock_build.return_value = service
            yield service

    @pytest.fixture
    def client(self, mock_service):
        """Create a GoogleCalendarClient with mocked SDK."""
        from mcp_calendar.providers.google import GoogleCalendarClient

        config = ProviderConfig(
            provider_type="google",
            token=TEST_TOKEN,
            extra={
                "refresh_token": TEST_REFRESH_TOKEN,
                "client_id": TEST_CLIENT_ID,
                "client_secret": TEST_CLIENT_SECRET,
            },
        )
        with patch("google.oauth2.credentials.Credentials"):
            return GoogleCalendarClient(config)

    # --- Calendars ---

    @pytest.mark.asyncio
    async def test_list_calendars(self, client, mock_service):
        mock_service.calendarList.return_value.list.return_value.execute.return_value = {
            "items": SAMPLE_CALENDARS,
        }
        result = await client.list_calendars()
        assert len(result) == 2
        assert result[0]["id"] == "primary"
        assert result[1]["summary"] == "Work Calendar"

    @pytest.mark.asyncio
    async def test_list_calendars_pagination(self, client, mock_service):
        """Verify pagination is followed when nextPageToken is present."""
        page1 = {"items": [SAMPLE_CALENDARS[0]], "nextPageToken": "page2"}
        page2 = {"items": [SAMPLE_CALENDARS[1]]}
        mock_service.calendarList.return_value.list.return_value.execute.side_effect = [
            page1,
            page2,
        ]
        result = await client.list_calendars()
        assert len(result) == 2
        assert result[0]["id"] == "primary"
        assert result[1]["id"] == "work@group.calendar.google.com"

    @pytest.mark.asyncio
    async def test_get_calendar(self, client, mock_service):
        mock_service.calendarList.return_value.get.return_value.execute.return_value = (
            SAMPLE_CALENDARS[0]
        )
        result = await client.get_calendar("primary")
        assert result["id"] == "primary"
        assert result["summary"] == "My Calendar"

    @pytest.mark.asyncio
    async def test_create_calendar(self, client, mock_service):
        created = {"id": "new-cal-id", "summary": "New Calendar"}
        mock_service.calendars.return_value.insert.return_value.execute.return_value = created
        result = await client.create_calendar("New Calendar", "A fresh calendar")
        assert result["id"] == "new-cal-id"
        mock_service.calendars.return_value.insert.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_calendar_no_description(self, client, mock_service):
        created = {"id": "new-cal-id-2", "summary": "Plain Calendar"}
        mock_service.calendars.return_value.insert.return_value.execute.return_value = created
        result = await client.create_calendar("Plain Calendar")
        assert result["summary"] == "Plain Calendar"

    @pytest.mark.asyncio
    async def test_update_calendar(self, client, mock_service):
        updated = {"id": "primary", "summary": "Updated Name"}
        mock_service.calendars.return_value.patch.return_value.execute.return_value = updated
        result = await client.update_calendar("primary", {"summary": "Updated Name"})
        assert result["summary"] == "Updated Name"

    @pytest.mark.asyncio
    async def test_delete_calendar(self, client, mock_service):
        mock_service.calendars.return_value.delete.return_value.execute.return_value = None
        await client.delete_calendar("cal-to-delete")
        mock_service.calendars.return_value.delete.assert_called_once()

    @pytest.mark.asyncio
    async def test_clear_calendar(self, client, mock_service):
        mock_service.calendars.return_value.clear.return_value.execute.return_value = None
        await client.clear_calendar("primary")
        mock_service.calendars.return_value.clear.assert_called_once()

    # --- Events ---

    @pytest.mark.asyncio
    async def test_list_events(self, client, mock_service):
        mock_service.events.return_value.list.return_value.execute.return_value = {
            "items": SAMPLE_EVENTS,
        }
        result = await client.list_events("primary")
        assert len(result) == 2
        assert result[0]["summary"] == "Team Meeting"

    @pytest.mark.asyncio
    async def test_list_events_with_time_range(self, client, mock_service):
        mock_service.events.return_value.list.return_value.execute.return_value = {
            "items": [SAMPLE_EVENTS[0]],
        }
        result = await client.list_events(
            "primary",
            time_min="2026-03-01T00:00:00Z",
            time_max="2026-03-02T00:00:00Z",
        )
        assert len(result) == 1

    @pytest.mark.asyncio
    async def test_list_events_pagination(self, client, mock_service):
        page1 = {"items": [SAMPLE_EVENTS[0]], "nextPageToken": "tok2"}
        page2 = {"items": [SAMPLE_EVENTS[1]]}
        mock_service.events.return_value.list.return_value.execute.side_effect = [
            page1,
            page2,
        ]
        result = await client.list_events("primary")
        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_get_event(self, client, mock_service):
        mock_service.events.return_value.get.return_value.execute.return_value = (
            SAMPLE_EVENTS[0]
        )
        result = await client.get_event("primary", "event1")
        assert result["id"] == "event1"
        assert result["summary"] == "Team Meeting"

    @pytest.mark.asyncio
    async def test_create_event_timed(self, client, mock_service):
        created = {"id": "new-event", "summary": "New Meeting"}
        mock_service.events.return_value.insert.return_value.execute.return_value = created
        result = await client.create_event(
            "primary",
            summary="New Meeting",
            start="2026-03-05T09:00:00Z",
            end="2026-03-05T10:00:00Z",
            description="Project kickoff",
            location="Room B",
        )
        assert result["id"] == "new-event"

    @pytest.mark.asyncio
    async def test_create_event_all_day(self, client, mock_service):
        created = {"id": "allday-event", "summary": "Holiday"}
        mock_service.events.return_value.insert.return_value.execute.return_value = created
        result = await client.create_event(
            "primary",
            summary="Holiday",
            start="2026-03-15",
            end="2026-03-16",
            all_day=True,
        )
        assert result["id"] == "allday-event"

    @pytest.mark.asyncio
    async def test_create_event_with_attendees(self, client, mock_service):
        created = {"id": "att-event", "summary": "Group Call"}
        mock_service.events.return_value.insert.return_value.execute.return_value = created
        result = await client.create_event(
            "primary",
            summary="Group Call",
            start="2026-03-10T14:00:00Z",
            end="2026-03-10T15:00:00Z",
            attendees=["alice@example.com", "bob@example.com"],
        )
        assert result["id"] == "att-event"

    @pytest.mark.asyncio
    async def test_update_event(self, client, mock_service):
        updated = {"id": "event1", "summary": "Updated Meeting"}
        mock_service.events.return_value.patch.return_value.execute.return_value = updated
        result = await client.update_event("primary", "event1", {"summary": "Updated Meeting"})
        assert result["summary"] == "Updated Meeting"

    @pytest.mark.asyncio
    async def test_delete_event(self, client, mock_service):
        mock_service.events.return_value.delete.return_value.execute.return_value = None
        await client.delete_event("primary", "event1")
        mock_service.events.return_value.delete.assert_called_once()

    @pytest.mark.asyncio
    async def test_quick_add_event(self, client, mock_service):
        created = {"id": "quick-event", "summary": "Lunch with Alice tomorrow"}
        mock_service.events.return_value.quickAdd.return_value.execute.return_value = created
        result = await client.quick_add_event("primary", "Lunch with Alice tomorrow")
        assert result["id"] == "quick-event"

    @pytest.mark.asyncio
    async def test_move_event(self, client, mock_service):
        moved = {"id": "event1", "summary": "Team Meeting"}
        mock_service.events.return_value.move.return_value.execute.return_value = moved
        result = await client.move_event("primary", "event1", "work-cal")
        assert result["id"] == "event1"

    @pytest.mark.asyncio
    async def test_list_event_instances(self, client, mock_service):
        instances = {"items": [SAMPLE_EVENTS[0], SAMPLE_EVENTS[0]]}
        mock_service.events.return_value.instances.return_value.execute.return_value = instances
        result = await client.list_event_instances("primary", "recurring-event-1")
        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_search_events(self, client, mock_service):
        mock_service.events.return_value.list.return_value.execute.return_value = {
            "items": [SAMPLE_EVENTS[0]],
        }
        result = await client.search_events("primary", "Team")
        assert len(result) == 1
        assert result[0]["summary"] == "Team Meeting"

    # --- RSVP ---

    @pytest.mark.asyncio
    async def test_accept_event(self, client, mock_service):
        event_data = {
            "id": "event1",
            "attendees": [
                {"email": "user@example.com", "self": True, "responseStatus": "needsAction"},
            ],
        }
        mock_service.events.return_value.get.return_value.execute.return_value = event_data
        patched = {"id": "event1", "attendees": [{"email": "user@example.com", "self": True, "responseStatus": "accepted"}]}
        mock_service.events.return_value.patch.return_value.execute.return_value = patched
        result = await client.accept_event("primary", "event1")
        assert result["id"] == "event1"

    @pytest.mark.asyncio
    async def test_decline_event(self, client, mock_service):
        event_data = {
            "id": "event1",
            "attendees": [
                {"email": "user@example.com", "self": True, "responseStatus": "needsAction"},
            ],
        }
        mock_service.events.return_value.get.return_value.execute.return_value = event_data
        patched = {"id": "event1", "attendees": [{"email": "user@example.com", "self": True, "responseStatus": "declined"}]}
        mock_service.events.return_value.patch.return_value.execute.return_value = patched
        result = await client.decline_event("primary", "event1")
        assert result["id"] == "event1"

    @pytest.mark.asyncio
    async def test_tentative_event(self, client, mock_service):
        event_data = {
            "id": "event1",
            "attendees": [
                {"email": "user@example.com", "self": True, "responseStatus": "needsAction"},
            ],
        }
        mock_service.events.return_value.get.return_value.execute.return_value = event_data
        patched = {"id": "event1", "attendees": [{"email": "user@example.com", "self": True, "responseStatus": "tentative"}]}
        mock_service.events.return_value.patch.return_value.execute.return_value = patched
        result = await client.tentative_event("primary", "event1")
        assert result["id"] == "event1"

    @pytest.mark.asyncio
    async def test_rsvp_organizer_self_fallback(self, client, mock_service):
        """When no attendee has self=True, fall back to organizer with self=True."""
        event_data = {
            "id": "event1",
            "organizer": {"email": "user@example.com", "self": True},
            "attendees": [
                {"email": "colleague@example.com", "responseStatus": "accepted"},
            ],
        }
        mock_service.events.return_value.get.return_value.execute.return_value = event_data
        mock_service.events.return_value.patch.return_value.execute.return_value = event_data
        result = await client.accept_event("primary", "event1")
        assert result["id"] == "event1"

    # --- Free/Busy ---

    @pytest.mark.asyncio
    async def test_get_free_busy(self, client, mock_service):
        mock_service.freebusy.return_value.query.return_value.execute.return_value = (
            SAMPLE_FREE_BUSY
        )
        result = await client.get_free_busy(
            "2026-03-01T00:00:00Z",
            "2026-03-02T00:00:00Z",
            calendars=["primary"],
        )
        assert "calendars" in result or "kind" in result

    @pytest.mark.asyncio
    async def test_get_free_busy_default_calendars(self, client, mock_service):
        """When no calendars specified, defaults to ['primary']."""
        mock_service.freebusy.return_value.query.return_value.execute.return_value = (
            SAMPLE_FREE_BUSY
        )
        result = await client.get_free_busy("2026-03-01T00:00:00Z", "2026-03-02T00:00:00Z")
        assert result is not None

    # --- ACL ---

    @pytest.mark.asyncio
    async def test_list_calendar_acl(self, client, mock_service):
        mock_service.acl.return_value.list.return_value.execute.return_value = {
            "items": SAMPLE_ACL_RULES,
        }
        result = await client.list_calendar_acl("primary")
        assert len(result) == 2
        assert result[0]["id"] == "user:user@example.com"

    @pytest.mark.asyncio
    async def test_create_calendar_acl(self, client, mock_service):
        created = {"id": "user:new@example.com", "scope": {"type": "user", "value": "new@example.com"}, "role": "writer"}
        mock_service.acl.return_value.insert.return_value.execute.return_value = created
        result = await client.create_calendar_acl("primary", "user", "new@example.com", "writer")
        assert result["role"] == "writer"

    @pytest.mark.asyncio
    async def test_delete_calendar_acl(self, client, mock_service):
        mock_service.acl.return_value.delete.return_value.execute.return_value = None
        await client.delete_calendar_acl("primary", "user:colleague@example.com")
        mock_service.acl.return_value.delete.assert_called_once()

    # --- Reminders ---

    @pytest.mark.asyncio
    async def test_list_reminders(self, client, mock_service):
        cal = {"defaultReminders": [{"method": "popup", "minutes": 10}]}
        mock_service.calendarList.return_value.get.return_value.execute.return_value = cal
        result = await client.list_reminders("primary")
        assert len(result) == 1
        assert result[0]["method"] == "popup"

    @pytest.mark.asyncio
    async def test_update_default_reminders(self, client, mock_service):
        updated = {"defaultReminders": [{"method": "email", "minutes": 30}]}
        mock_service.calendarList.return_value.patch.return_value.execute.return_value = updated
        result = await client.update_default_reminders(
            "primary", [{"method": "email", "minutes": 30}]
        )
        assert result["defaultReminders"][0]["minutes"] == 30

    # --- Settings ---

    @pytest.mark.asyncio
    async def test_get_settings(self, client, mock_service):
        mock_service.settings.return_value.list.return_value.execute.return_value = SAMPLE_SETTINGS
        result = await client.get_settings()
        assert "items" in result
        assert len(result["items"]) == 2

    @pytest.mark.asyncio
    async def test_get_colors(self, client, mock_service):
        mock_service.colors.return_value.get.return_value.execute.return_value = SAMPLE_COLORS
        result = await client.get_colors()
        assert "calendar" in result
        assert "event" in result
