"""Google Calendar API v3 client using google-api-python-client SDK."""

from __future__ import annotations

import asyncio

from hardmcp.client import BaseClient
from hardmcp.config import ProviderConfig
from mcp_calendar.client import CalendarClient


class GoogleCalendarClient(CalendarClient, BaseClient):
    """Google Calendar API v3 client.

    Uses the ``google-api-python-client`` SDK for all API interactions.
    All SDK calls are synchronous, so each call is wrapped with
    ``asyncio.to_thread`` to avoid blocking the event loop.
    """

    def __init__(self, config: ProviderConfig):
        super().__init__(config)

        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = Credentials(
            token=config.token,
            refresh_token=config.extra.get("refresh_token", ""),
            client_id=config.extra.get("client_id", ""),
            client_secret=config.extra.get("client_secret", ""),
            token_uri="https://oauth2.googleapis.com/token",
        )
        self._service = build("calendar", "v3", credentials=creds)

    async def close(self) -> None:
        self._service.close()

    # ------------------------------------------------------------------
    # Internal helper
    # ------------------------------------------------------------------

    async def _run(self, request):
        """Execute a Google API request object in a background thread."""
        return await asyncio.to_thread(request.execute)

    # ------------------------------------------------------------------
    # RSVP helper
    # ------------------------------------------------------------------

    async def _rsvp(self, calendar_id: str, event_id: str, response_status: str) -> dict:
        """Update the authenticated user's RSVP status on an event.

        Fetches the event, locates the ``self`` attendee entry, sets the
        requested *responseStatus*, and patches the event back.
        """
        event = await self.get_event(calendar_id, event_id)

        attendees: list[dict] = event.get("attendees", [])
        for attendee in attendees:
            if attendee.get("self"):
                attendee["responseStatus"] = response_status
                break
        else:
            # If the authenticated user is not yet in the attendee list the
            # organizer may have omitted themselves.  Attempt to use the
            # organizer email as a fallback identifier.
            organizer = event.get("organizer", {})
            if organizer.get("self"):
                attendees.append(
                    {
                        "email": organizer.get("email", ""),
                        "self": True,
                        "responseStatus": response_status,
                    }
                )
            else:
                # Cannot determine user identity — add a placeholder that the
                # API will resolve based on the authenticated credentials.
                attendees.append(
                    {"self": True, "responseStatus": response_status}
                )

        return await self._run(
            self._service.events().patch(
                calendarId=calendar_id,
                eventId=event_id,
                body={"attendees": attendees},
            )
        )

    # ------------------------------------------------------------------
    # Calendars
    # ------------------------------------------------------------------

    async def list_calendars(self) -> list[dict]:
        items: list[dict] = []
        page_token: str | None = None
        while True:
            result = await self._run(
                self._service.calendarList().list(
                    pageToken=page_token,
                )
            )
            items.extend(result.get("items", []))
            page_token = result.get("nextPageToken")
            if not page_token:
                break
        return items

    async def get_calendar(self, calendar_id: str) -> dict:
        return await self._run(
            self._service.calendarList().get(calendarId=calendar_id)
        )

    async def create_calendar(self, name: str, description: str = "") -> dict:
        body: dict = {"summary": name}
        if description:
            body["description"] = description
        return await self._run(
            self._service.calendars().insert(body=body)
        )

    async def update_calendar(self, calendar_id: str, data: dict) -> dict:
        return await self._run(
            self._service.calendars().patch(calendarId=calendar_id, body=data)
        )

    async def delete_calendar(self, calendar_id: str) -> None:
        await self._run(
            self._service.calendars().delete(calendarId=calendar_id)
        )

    async def clear_calendar(self, calendar_id: str) -> None:
        await self._run(
            self._service.calendars().clear(calendarId=calendar_id)
        )

    # ------------------------------------------------------------------
    # Events
    # ------------------------------------------------------------------

    async def list_events(
        self,
        calendar_id: str,
        time_min: str | None = None,
        time_max: str | None = None,
        max_results: int = 250,
    ) -> list[dict]:
        kwargs: dict = {
            "calendarId": calendar_id,
            "maxResults": max_results,
            "singleEvents": True,
            "orderBy": "startTime",
        }
        if time_min:
            kwargs["timeMin"] = time_min
        if time_max:
            kwargs["timeMax"] = time_max

        items: list[dict] = []
        page_token: str | None = None
        while True:
            if page_token:
                kwargs["pageToken"] = page_token
            result = await self._run(self._service.events().list(**kwargs))
            items.extend(result.get("items", []))
            page_token = result.get("nextPageToken")
            if not page_token or len(items) >= max_results:
                break
        return items[:max_results]

    async def get_event(self, calendar_id: str, event_id: str) -> dict:
        return await self._run(
            self._service.events().get(calendarId=calendar_id, eventId=event_id)
        )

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
        if all_day:
            start_body: dict = {"date": start}
            end_body: dict = {"date": end}
        else:
            start_body = {"dateTime": start}
            end_body = {"dateTime": end}

        body: dict = {
            "summary": summary,
            "start": start_body,
            "end": end_body,
        }
        if description:
            body["description"] = description
        if location:
            body["location"] = location
        if attendees:
            body["attendees"] = [{"email": email} for email in attendees]
        if recurrence:
            body["recurrence"] = recurrence
        if reminders is not None:
            body["reminders"] = reminders

        return await self._run(
            self._service.events().insert(calendarId=calendar_id, body=body)
        )

    async def update_event(self, calendar_id: str, event_id: str, data: dict) -> dict:
        return await self._run(
            self._service.events().patch(
                calendarId=calendar_id, eventId=event_id, body=data
            )
        )

    async def delete_event(self, calendar_id: str, event_id: str) -> None:
        await self._run(
            self._service.events().delete(calendarId=calendar_id, eventId=event_id)
        )

    async def quick_add_event(self, calendar_id: str, text: str) -> dict:
        return await self._run(
            self._service.events().quickAdd(calendarId=calendar_id, text=text)
        )

    async def move_event(
        self, calendar_id: str, event_id: str, destination_calendar_id: str
    ) -> dict:
        return await self._run(
            self._service.events().move(
                calendarId=calendar_id,
                eventId=event_id,
                destination=destination_calendar_id,
            )
        )

    async def list_event_instances(
        self,
        calendar_id: str,
        event_id: str,
        time_min: str | None = None,
        time_max: str | None = None,
    ) -> list[dict]:
        kwargs: dict = {
            "calendarId": calendar_id,
            "eventId": event_id,
        }
        if time_min:
            kwargs["timeMin"] = time_min
        if time_max:
            kwargs["timeMax"] = time_max

        items: list[dict] = []
        page_token: str | None = None
        while True:
            if page_token:
                kwargs["pageToken"] = page_token
            result = await self._run(self._service.events().instances(**kwargs))
            items.extend(result.get("items", []))
            page_token = result.get("nextPageToken")
            if not page_token:
                break
        return items

    async def search_events(self, calendar_id: str, query: str) -> list[dict]:
        items: list[dict] = []
        page_token: str | None = None
        while True:
            kwargs: dict = {
                "calendarId": calendar_id,
                "q": query,
            }
            if page_token:
                kwargs["pageToken"] = page_token
            result = await self._run(self._service.events().list(**kwargs))
            items.extend(result.get("items", []))
            page_token = result.get("nextPageToken")
            if not page_token:
                break
        return items

    # ------------------------------------------------------------------
    # RSVP
    # ------------------------------------------------------------------

    async def accept_event(self, calendar_id: str, event_id: str) -> dict:
        return await self._rsvp(calendar_id, event_id, "accepted")

    async def decline_event(self, calendar_id: str, event_id: str) -> dict:
        return await self._rsvp(calendar_id, event_id, "declined")

    async def tentative_event(self, calendar_id: str, event_id: str) -> dict:
        return await self._rsvp(calendar_id, event_id, "tentative")

    # ------------------------------------------------------------------
    # Free/Busy
    # ------------------------------------------------------------------

    async def get_free_busy(
        self,
        time_min: str,
        time_max: str,
        calendars: list[str] | None = None,
    ) -> dict:
        calendar_ids = calendars or ["primary"]
        body: dict = {
            "timeMin": time_min,
            "timeMax": time_max,
            "items": [{"id": cid} for cid in calendar_ids],
        }
        return await self._run(self._service.freebusy().query(body=body))

    # ------------------------------------------------------------------
    # Sharing / ACL
    # ------------------------------------------------------------------

    async def list_calendar_acl(self, calendar_id: str) -> list[dict]:
        items: list[dict] = []
        page_token: str | None = None
        while True:
            kwargs: dict = {"calendarId": calendar_id}
            if page_token:
                kwargs["pageToken"] = page_token
            result = await self._run(self._service.acl().list(**kwargs))
            items.extend(result.get("items", []))
            page_token = result.get("nextPageToken")
            if not page_token:
                break
        return items

    async def create_calendar_acl(
        self, calendar_id: str, scope_type: str, scope_value: str, role: str
    ) -> dict:
        body: dict = {
            "scope": {
                "type": scope_type,
                "value": scope_value,
            },
            "role": role,
        }
        return await self._run(
            self._service.acl().insert(calendarId=calendar_id, body=body)
        )

    async def delete_calendar_acl(self, calendar_id: str, rule_id: str) -> None:
        await self._run(
            self._service.acl().delete(calendarId=calendar_id, ruleId=rule_id)
        )

    # ------------------------------------------------------------------
    # Reminders / Notifications
    # ------------------------------------------------------------------

    async def list_reminders(self, calendar_id: str) -> list[dict]:
        calendar = await self._run(
            self._service.calendarList().get(calendarId=calendar_id)
        )
        return calendar.get("defaultReminders", [])

    async def update_default_reminders(
        self, calendar_id: str, reminders: list[dict]
    ) -> dict:
        return await self._run(
            self._service.calendarList().patch(
                calendarId=calendar_id,
                body={"defaultReminders": reminders},
            )
        )

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------

    async def get_settings(self) -> dict:
        items: list[dict] = []
        page_token: str | None = None
        while True:
            kwargs: dict = {}
            if page_token:
                kwargs["pageToken"] = page_token
            result = await self._run(self._service.settings().list(**kwargs))
            items.extend(result.get("items", []))
            page_token = result.get("nextPageToken")
            if not page_token:
                break
        return {"items": items}

    async def get_colors(self) -> dict:
        return await self._run(self._service.colors().get())
