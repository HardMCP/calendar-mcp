"""Tests for tool registration -- verify permission system controls tool visibility."""

import pytest
from unittest.mock import MagicMock, patch

from fastmcp import FastMCP

from hardmcp.config import ProviderConfig
from hardmcp.permissions import PermissionCategory, PermissionConfig
from mcp_calendar.tools import register_all


def _make_mcp_and_register(perms: PermissionConfig) -> FastMCP:
    """Create a FastMCP instance and register all tools with given permissions."""
    mcp = FastMCP("test-calendar")
    config = ProviderConfig(
        provider_type="google",
        base_url="https://calendar.example.com",
        token="test-token",
    )
    client = MagicMock()
    register_all(mcp, config, perms, client)
    return mcp


def _get_tool_names(mcp: FastMCP) -> set[str]:
    """Extract registered tool names from a FastMCP instance."""
    return {k.split(":")[1].split("@")[0] for k in mcp._local_provider._components if k.startswith("tool:")}


# All tools expected when all permissions are enabled
ALL_READ_TOOLS = {
    "export_events_batch",
    "find_free_slots",
    "get_calendar",
    "get_colors",
    "get_event",
    "get_free_busy",
    "get_settings",
    "get_today_agenda",
    "get_week_agenda",
    "list_calendar_acl",
    "list_calendars",
    "list_event_instances",
    "list_events",
    "list_reminders",
    "search_events",
}

ALL_WRITE_TOOLS = {
    "accept_event",
    "batch_rsvp",
    "create_calendar",
    "create_calendar_acl",
    "create_event",
    "decline_event",
    "move_event",
    "quick_add_event",
    "tentative_event",
    "update_calendar",
    "update_default_reminders",
    "update_event",
}

ALL_DELETE_TOOLS = {
    "clear_calendar",
    "delete_calendar",
    "delete_calendar_acl",
    "delete_event",
}

ALL_TOOLS = ALL_READ_TOOLS | ALL_WRITE_TOOLS | ALL_DELETE_TOOLS


class TestToolRegistration:
    """Verify tool registration with different permission configs."""

    def test_all_tools_registered_with_full_permissions(self):
        """All tools should be registered when all permissions are enabled."""
        perms = PermissionConfig(read=True, write=True, delete=True)
        mcp = _make_mcp_and_register(perms)
        names = _get_tool_names(mcp)
        assert names == ALL_TOOLS

    def test_tool_count_with_full_permissions(self):
        """Verify exact tool count with full permissions."""
        perms = PermissionConfig(read=True, write=True, delete=True)
        mcp = _make_mcp_and_register(perms)
        names = _get_tool_names(mcp)
        assert len(names) == 31

    def test_delete_tools_hidden_when_delete_false(self):
        """Delete tools should not be registered when delete=False."""
        perms = PermissionConfig(read=True, write=True, delete=False)
        mcp = _make_mcp_and_register(perms)
        names = _get_tool_names(mcp)
        for tool_name in ALL_DELETE_TOOLS:
            assert tool_name not in names, f"{tool_name} should be hidden"
        # Read and write tools should still be present
        for tool_name in ALL_READ_TOOLS | ALL_WRITE_TOOLS:
            assert tool_name in names, f"{tool_name} should be registered"

    def test_write_tools_hidden_when_write_false(self):
        """Write tools should not be registered when write=False."""
        perms = PermissionConfig(read=True, write=False, delete=False)
        mcp = _make_mcp_and_register(perms)
        names = _get_tool_names(mcp)
        for tool_name in ALL_WRITE_TOOLS:
            assert tool_name not in names, f"{tool_name} should be hidden"
        for tool_name in ALL_DELETE_TOOLS:
            assert tool_name not in names, f"{tool_name} should be hidden"
        # Read tools should still be present
        for tool_name in ALL_READ_TOOLS:
            assert tool_name in names, f"{tool_name} should be registered"

    def test_read_tools_hidden_when_read_false(self):
        """Read tools should not be registered when read=False."""
        perms = PermissionConfig(read=False, write=False, delete=False)
        mcp = _make_mcp_and_register(perms)
        names = _get_tool_names(mcp)
        assert len(names) == 0

    def test_only_read_tools_with_default_permissions(self):
        """Default permissions (read=True, write=True, delete=False) exclude delete tools."""
        perms = PermissionConfig()  # defaults
        mcp = _make_mcp_and_register(perms)
        names = _get_tool_names(mcp)
        expected = ALL_READ_TOOLS | ALL_WRITE_TOOLS
        assert names == expected

    def test_atomic_deny_overrides_meta(self):
        """Atomic deny should hide a tool even if its category is allowed."""
        perms = PermissionConfig(
            read=True,
            write=True,
            delete=True,
            deny_tools=frozenset({"create_event", "list_calendars"}),
        )
        mcp = _make_mcp_and_register(perms)
        names = _get_tool_names(mcp)
        assert "create_event" not in names
        assert "list_calendars" not in names
        # Other tools in same categories should still be registered
        assert "get_calendar" in names
        assert "update_event" in names

    def test_atomic_allow_overrides_meta_denial(self):
        """Atomic allow should register a tool even if its category is denied."""
        perms = PermissionConfig(
            read=True,
            write=True,
            delete=False,
            allow_tools=frozenset({"delete_event"}),
        )
        mcp = _make_mcp_and_register(perms)
        names = _get_tool_names(mcp)
        assert "delete_event" in names
        # Other delete tools should still be hidden
        assert "delete_calendar" not in names
        assert "clear_calendar" not in names
        assert "delete_calendar_acl" not in names

    def test_atomic_deny_beats_atomic_allow(self):
        """Atomic deny should take precedence over atomic allow."""
        perms = PermissionConfig(
            read=True,
            write=True,
            delete=True,
            allow_tools=frozenset({"delete_event"}),
            deny_tools=frozenset({"delete_event"}),
        )
        mcp = _make_mcp_and_register(perms)
        names = _get_tool_names(mcp)
        assert "delete_event" not in names

    def test_read_only_mode(self):
        """Read-only mode should only expose read tools."""
        perms = PermissionConfig(read=True, write=False, delete=False)
        mcp = _make_mcp_and_register(perms)
        names = _get_tool_names(mcp)
        assert names == ALL_READ_TOOLS
