"""Shared test fixtures for mcp-calendar.

Unit tests use unittest.mock to mock provider SDKs (Google API, caldav, win32com).
"""

import pytest

import mcp_calendar.providers as providers_mod


# --- Test constants ---

TEST_TOKEN = "test-oauth-token"
TEST_REFRESH_TOKEN = "test-refresh-token"
TEST_CLIENT_ID = "test-client-id"
TEST_CLIENT_SECRET = "test-client-secret"
TEST_CALDAV_URL = "https://caldav.example.com/dav/"
TEST_CALDAV_USERNAME = "testuser"
TEST_CALDAV_PASSWORD = "testpass"


@pytest.fixture(autouse=True)
def reset_client():
    """Reset cached clients between tests."""
    providers_mod._client = None
    yield
    providers_mod._client = None


@pytest.fixture
def test_settings(monkeypatch):
    """Provide test settings for the Google provider."""
    monkeypatch.setenv("MCP_PROVIDER_TYPE", "google")
    monkeypatch.setenv("MCP_PROVIDER_TOKEN", TEST_TOKEN)
    monkeypatch.setenv("MCP_PROVIDER_REFRESH_TOKEN", TEST_REFRESH_TOKEN)
    monkeypatch.setenv("MCP_PROVIDER_CLIENT_ID", TEST_CLIENT_ID)
    monkeypatch.setenv("MCP_PROVIDER_CLIENT_SECRET", TEST_CLIENT_SECRET)


@pytest.fixture
def caldav_settings(monkeypatch):
    """Provide test settings for the CalDAV provider."""
    monkeypatch.setenv("MCP_PROVIDER_TYPE", "caldav")
    monkeypatch.setenv("MCP_PROVIDER_URL", TEST_CALDAV_URL)
    monkeypatch.setenv("MCP_PROVIDER_TOKEN", TEST_CALDAV_PASSWORD)
    monkeypatch.setenv("MCP_PROVIDER_USERNAME", TEST_CALDAV_USERNAME)
    monkeypatch.setenv("MCP_PROVIDER_PASSWORD", TEST_CALDAV_PASSWORD)


@pytest.fixture
def outlook_settings(monkeypatch):
    """Provide test settings for the Outlook provider."""
    monkeypatch.setenv("MCP_PROVIDER_TYPE", "outlook")
    monkeypatch.setenv("MCP_PROVIDER_TOKEN", "unused")


# --- Sample response data ---

SAMPLE_CALENDARS = [
    {
        "id": "primary",
        "summary": "My Calendar",
        "description": "Main calendar",
        "timeZone": "America/New_York",
        "colorId": "1",
        "primary": True,
        "accessRole": "owner",
    },
    {
        "id": "work@group.calendar.google.com",
        "summary": "Work Calendar",
        "description": "Work schedule",
        "timeZone": "America/Chicago",
        "colorId": "2",
        "primary": False,
        "accessRole": "writer",
    },
]

SAMPLE_EVENTS = [
    {
        "id": "event1",
        "summary": "Team Meeting",
        "description": "Weekly sync",
        "location": "Conference Room A",
        "start": {"dateTime": "2026-03-01T10:00:00-05:00"},
        "end": {"dateTime": "2026-03-01T11:00:00-05:00"},
        "status": "confirmed",
        "organizer": {"email": "boss@example.com"},
        "attendees": [
            {"email": "user@example.com", "self": True, "responseStatus": "accepted"},
            {"email": "colleague@example.com", "responseStatus": "needsAction"},
        ],
        "htmlLink": "https://calendar.google.com/event?eid=event1",
        "created": "2026-02-20T12:00:00.000Z",
        "updated": "2026-02-25T08:00:00.000Z",
    },
    {
        "id": "event2",
        "summary": "Lunch Break",
        "description": "",
        "location": "",
        "start": {"dateTime": "2026-03-01T12:00:00-05:00"},
        "end": {"dateTime": "2026-03-01T13:00:00-05:00"},
        "status": "confirmed",
        "created": "2026-02-21T09:00:00.000Z",
        "updated": "2026-02-21T09:00:00.000Z",
    },
]

SAMPLE_ALL_DAY_EVENT = {
    "id": "event3",
    "summary": "Company Holiday",
    "start": {"date": "2026-03-15"},
    "end": {"date": "2026-03-16"},
    "status": "confirmed",
}

SAMPLE_ACL_RULES = [
    {
        "id": "user:user@example.com",
        "scope": {"type": "user", "value": "user@example.com"},
        "role": "owner",
    },
    {
        "id": "user:colleague@example.com",
        "scope": {"type": "user", "value": "colleague@example.com"},
        "role": "reader",
    },
]

SAMPLE_FREE_BUSY = {
    "kind": "calendar#freeBusy",
    "timeMin": "2026-03-01T00:00:00Z",
    "timeMax": "2026-03-02T00:00:00Z",
    "calendars": {
        "primary": {
            "busy": [
                {"start": "2026-03-01T10:00:00Z", "end": "2026-03-01T11:00:00Z"},
                {"start": "2026-03-01T14:00:00Z", "end": "2026-03-01T15:00:00Z"},
            ]
        }
    },
}

SAMPLE_SETTINGS = {
    "items": [
        {"id": "timezone", "value": "America/New_York"},
        {"id": "dateFieldOrder", "value": "MDY"},
    ]
}

SAMPLE_COLORS = {
    "calendar": {
        "1": {"background": "#ac725e", "foreground": "#1d1d1d"},
        "2": {"background": "#d06b64", "foreground": "#1d1d1d"},
    },
    "event": {
        "1": {"background": "#a4bdfc", "foreground": "#1d1d1d"},
    },
}
