"""Sharing / ACL tools + free/busy."""

import json

from fastmcp import FastMCP

from hardmcp.models.calendar import AclRule
from hardmcp.permissions import PermissionCategory, PermissionConfig
from hardmcp.server import tool_with_permission


def register(mcp: FastMCP, perms: PermissionConfig, client) -> None:
    @tool_with_permission(mcp, perms, PermissionCategory.READ)
    async def list_calendar_acl(calendar_id: str) -> str:
        """List access control rules for a calendar.

        Args:
            calendar_id: The calendar ID.
        """
        data = await client.list_calendar_acl(calendar_id)
        rules = [AclRule(**d) for d in data]
        return "\n".join(str(r) for r in rules)

    @tool_with_permission(mcp, perms, PermissionCategory.WRITE)
    async def create_calendar_acl(
        calendar_id: str, scope_type: str, scope_value: str, role: str
    ) -> str:
        """Create an access control rule for a calendar.

        Args:
            calendar_id: The calendar ID.
            scope_type: Scope type (e.g. "user", "group", "domain").
            scope_value: Scope value (e.g. email address, domain name).
            role: Access role (e.g. "reader", "writer", "owner").
        """
        data = await client.create_calendar_acl(calendar_id, scope_type, scope_value, role)
        return str(AclRule(**data))

    @tool_with_permission(mcp, perms, PermissionCategory.DELETE)
    async def delete_calendar_acl(calendar_id: str, rule_id: str) -> str:
        """Delete an access control rule from a calendar.

        Args:
            calendar_id: The calendar ID.
            rule_id: The ACL rule ID.
        """
        await client.delete_calendar_acl(calendar_id, rule_id)
        return f"ACL rule {rule_id} deleted."

    @tool_with_permission(mcp, perms, PermissionCategory.READ)
    async def get_free_busy(time_min: str, time_max: str, calendars: str = "") -> str:
        """Get free/busy information for one or more calendars.

        Args:
            time_min: Start of time range (ISO 8601 format).
            time_max: End of time range (ISO 8601 format).
            calendars: Comma-separated calendar IDs (leave empty for primary).
        """
        cal_list = (
            [c.strip() for c in calendars.split(",") if c.strip()] if calendars else None
        )
        data = await client.get_free_busy(time_min, time_max, cal_list)
        return json.dumps(data, indent=2)
