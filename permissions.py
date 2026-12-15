from logger import logger

TOOL_PERMISSIONS: dict[str, set[str]] = {
    "research": {
        "search_web",
        "read_webpage",
        "add_research_note",
        "get_research_notes",
        "verify_finding",
    },
}


def is_tool_allowed(agent_name: str, tool_name: str) -> bool:
    """Return True when the given agent role is permitted to execute the tool."""
    allowed_tools = TOOL_PERMISSIONS.get(agent_name, set())
    allowed = tool_name in allowed_tools
    if not allowed:
        logger.warning(
            "Permission denied for agent=%r attempting tool=%r",
            agent_name,
            tool_name,
        )
    return allowed
