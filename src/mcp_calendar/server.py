"""mcp-calendar MCP server."""
from hardmcp.server import create_mcp_server
from mcp_calendar.providers import create_client
from mcp_calendar.tools import register_all

mcp, main = create_mcp_server(
    "mcp-calendar",
    register_all,
    create_client,
    lambda c: c.close(),
)

if __name__ == "__main__":
    main()
