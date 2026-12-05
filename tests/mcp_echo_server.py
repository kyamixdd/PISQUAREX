from mcp.server.fastmcp import FastMCP

server = FastMCP("pi2x-test-server")


@server.tool()
def add_numbers(left: int, right: int) -> int:
    """Add two integers and return their sum."""
    return left + right


if __name__ == "__main__":
    server.run()
