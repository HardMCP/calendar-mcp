"""Abstract base class for calendar provider clients."""

from __future__ import annotations

from abc import abstractmethod

from hardmcp.client import BaseClient


class CalendarClient(BaseClient):
    """Abstract calendar provider client.

    All provider-specific API mapping happens in the provider implementation.
    """

    # --- Calendars ---

    @abstractmethod
    async def list_calendars(self) -> list[dict]: ...

    @abstractmethod
    async def get_calendar(self, calendar_id: str) -> dict: ...

    @abstractmethod
    async def create_calendar(self, name: str, description: str = "") -> dict: ...

    @abstractmethod
    async def update_calendar(self, calendar_id: str, data: dict) -> dict: ...

    @abstractmethod
    async def delete_calendar(self, calendar_id: str) -> None: ...

    @abstractmethod
    async def clear_calendar(self, calendar_id: str) -> None: ...

    # --- Events ---

    @abstractmethod
    async def list_events(
        self,
        calendar_id: str,
        time_min: str | None = None,
        time_max: str | None = None,
        max_results: int = 250,
    ) -> list[dict]: ...

    @abstractmethod
    async def get_event(self, calendar_id: str, event_id: str) -> dict: ...

    @abstractmethod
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
    ) -> dict: ...

    @abstractmethod
    async def update_event(self, calendar_id: str, event_id: str, data: dict) -> dict: ...

    @abstractmethod
    async def delete_event(self, calendar_id: str, event_id: str) -> None: ...

    @abstractmethod
    async def quick_add_event(self, calendar_id: str, text: str) -> dict: ...

    @abstractmethod
    async def move_event(self, calendar_id: str, event_id: str, destination_calendar_id: str) -> dict: ...

    @abstractmethod
    async def list_event_instances(
        self,
        calendar_id: str,
        event_id: str,
        time_min: str | None = None,
        time_max: str | None = None,
    ) -> list[dict]: ...

    @abstractmethod
    async def search_events(self, calendar_id: str, query: str) -> list[dict]: ...

    # --- RSVP ---

    @abstractmethod
    async def accept_event(self, calendar_id: str, event_id: str) -> dict: ...

    @abstractmethod
    async def decline_event(self, calendar_id: str, event_id: str) -> dict: ...

    @abstractmethod
    async def tentative_event(self, calendar_id: str, event_id: str) -> dict: ...

    # --- Free/Busy ---

    @abstractmethod
    async def get_free_busy(
        self, time_min: str, time_max: str, calendars: list[str] | None = None
    ) -> dict: ...

    # --- Sharing / ACL ---

    @abstractmethod
    async def list_calendar_acl(self, calendar_id: str) -> list[dict]: ...

    @abstractmethod
    async def create_calendar_acl(
        self, calendar_id: str, scope_type: str, scope_value: str, role: str
    ) -> dict: ...

    @abstractmethod
    async def delete_calendar_acl(self, calendar_id: str, rule_id: str) -> None: ...

    # --- Reminders / Notifications ---

    @abstractmethod
    async def list_reminders(self, calendar_id: str) -> list[dict]: ...

    @abstractmethod
    async def update_default_reminders(self, calendar_id: str, reminders: list[dict]) -> dict: ...

    # --- Settings ---

    @abstractmethod
    async def get_settings(self) -> dict: ...

    @abstractmethod
    async def get_colors(self) -> dict: ...
