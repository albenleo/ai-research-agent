import json
from collections.abc import Callable
from typing import Any

from config import MAX_STEPS, TARGET_VERIFIED_NOTES
from llm import call_llm
from logger import logger
from permissions import is_tool_allowed
from tools import (
    add_research_note,
    clear_research_notes,
    get_research_notes,
    get_verified_research_notes,
    read_webpage,
    search_web,
    verify_finding,
)
from validation import validate_topic

AVAILABLE_TOOLS: dict[str, Callable[..., Any]] = {
    "search_web": search_web,
    "read_webpage": read_webpage,
    "add_research_note": add_research_note,
    "get_research_notes": get_research_notes,
    "verify_finding": verify_finding,
}

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_web",
            "description": "Search the web using DuckDuckGo.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query."},
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum number of results.",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_webpage",
            "description": "Extract body text from a URL.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Webpage URL."},
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_research_note",
            "description": (
                "Store an unverified research finding. "
                "Accepts exactly three arguments: source, finding, evidence."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "source": {
                        "type": "string",
                        "description": "The URL or name of the source.",
                    },
                    "finding": {
                        "type": "string",
                        "description": "The specific claim or conclusion extracted from the source.",
                    },
                    "evidence": {
                        "type": "string",
                        "description": "The text or information from the source that supports the finding.",
                    },
                },
                "required": ["source", "finding", "evidence"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_research_notes",
            "description": "Return all stored research notes.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "verify_finding",
            "description": "Verify whether the supplied evidence supports the finding.",
            "parameters": {
                "type": "object",
                "properties": {
                    "source": {"type": "string"},
                    "finding": {"type": "string"},
                    "evidence": {"type": "string"},
                },
                "required": ["source", "finding", "evidence"],
            },
        },
    },
]


def generate_report(user_request: str, verified_notes: list[dict[str, Any]]) -> str:
    """Generate the final Markdown report from stored verified findings."""
    logger.info(
        "Synthesizing Markdown report for topic=%r using %d verified notes",
        user_request,
        len(verified_notes),
    )
    notes_summary = "\n\n".join(
        [
            f"Source: {n['source']}\nFinding: {n['finding']}\nEvidence: {n['evidence']}"
            for n in verified_notes
        ]
    )

    message = call_llm(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a research analyst. Write a concise, professional "
                    "research report in clean Markdown using headers and bullet points."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Topic: {user_request}\n\n"
                    f"Verified Findings:\n{notes_summary}\n\n"
                    "Produce a structured Markdown report."
                ),
            },
        ]
    )
    return message.content or ""


def _parse_tool_arguments(raw_args: Any) -> dict[str, Any]:
    """Safely parse tool arguments from JSON string or dict."""
    if isinstance(raw_args, dict):
        return raw_args
    if isinstance(raw_args, str):
        try:
            parsed = json.loads(raw_args or "{}")
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            logger.warning("Failed to decode tool JSON arguments: %r", raw_args)
            return {}
    return {}


def _auto_verify_latest_note(emit: Callable[[dict[str, Any]], None]) -> bool:
    """Verify the most recently stored research note if present."""
    notes = get_research_notes()
    if not notes:
        return False
    latest = notes[-1]
    verify_finding(latest["source"], latest["finding"], latest["evidence"])
    emit(
        {
            "type": "verification",
            "message": "Verified recorded note automatically",
        }
    )
    return True


def _finalize_report(
    user_request: str,
    verified_notes: list[dict[str, Any]],
    emit: Callable[[dict[str, Any]], None],
    step: int,
    status_message: str,
) -> str:
    """Emit synthesis progress, generate the final report, and emit completion."""
    emit({"type": "step", "step": step, "message": status_message})
    report = generate_report(user_request, verified_notes)
    emit({"type": "complete", "report": report})
    logger.info("Research completed for topic=%r", user_request)
    return report


def research_agent(
    user_request: str,
    max_steps: int = MAX_STEPS,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> str | None:
    """Run the iterative research, verification, and synthesis loop."""
    user_request = validate_topic(user_request)
    clear_research_notes()
    logger.info(
        "Starting research_agent for topic=%r (max_steps=%d, target_verified=%d)",
        user_request,
        max_steps,
        TARGET_VERIFIED_NOTES,
    )

    def emit(data: dict[str, Any]) -> None:
        if progress_callback:
            progress_callback(data)

    emit(
        {
            "type": "plan",
            "message": "Research plan created",
            "plan": "1. Search web\n2. Extract facts\n3. Synthesize report",
        }
    )

    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": (
                "You are an automated research assistant. Follow this loop strictly:\n"
                "1. Call search_web\n"
                "2. Call read_webpage\n"
                "3. Call add_research_note with key facts.\n"
                "Do NOT read more than 2 pages without taking notes."
            ),
        },
        {"role": "user", "content": f"Research Topic: {user_request}"},
    ]

    for step in range(max_steps):
        verified = get_verified_research_notes()

        if len(verified) >= TARGET_VERIFIED_NOTES:
            try:
                return _finalize_report(
                    user_request,
                    verified,
                    emit,
                    step + 1,
                    "Target research findings met. Writing final report...",
                )
            except Exception as err:
                logger.error("Report generation failed: %s", err)
                emit({"type": "error", "message": f"Report generation error: {err!s}"})
                return None

        if step >= 6 and len(verified) >= 1:
            logger.warning(
                "Step cap reached (%d); synthesizing available %d verified note(s)",
                step,
                len(verified),
            )
            try:
                return _finalize_report(
                    user_request,
                    verified,
                    emit,
                    step + 1,
                    "Maximum research depth reached. Synthesizing available findings...",
                )
            except Exception as err:
                logger.error("Report generation failed: %s", err)
                emit({"type": "error", "message": f"Report generation error: {err!s}"})
                return None

        logger.info("Agent step %d/%d", step + 1, max_steps)
        emit({"type": "step", "step": step + 1, "message": f"Agent step {step + 1}"})

        try:
            message = call_llm(
                messages=messages,
                tools=TOOLS,
                temperature=0.1,
            )
        except Exception as err:
            logger.error("Agent step %d LLM call failed: %s", step + 1, err)
            emit({"type": "error", "message": f"Execution error: {err!s}"})
            return None

        messages.append(message.model_dump(exclude_none=True))

        if not message.tool_calls:
            if not _auto_verify_latest_note(emit):
                messages.append(
                    {
                        "role": "user",
                        "content": "Please invoke a tool to continue research.",
                    }
                )
            continue

        for tool_call in message.tool_calls:
            t_name = tool_call.function.name
            t_args = _parse_tool_arguments(tool_call.function.arguments)

            logger.info("Tool requested: %s", t_name)
            emit({"type": "tool", "tool": t_name, "message": f"Using tool: {t_name}"})

            if not is_tool_allowed("research", t_name):
                res: Any = f"Permission denied for tool: {t_name}"
            else:
                t_func = AVAILABLE_TOOLS.get(t_name)
                if t_func:
                    try:
                        res = t_func(**t_args)
                        emit(
                            {
                                "type": "tool_complete",
                                "tool": t_name,
                                "message": f"Completed: {t_name}",
                            }
                        )
                    except Exception as err:
                        logger.error("Error executing tool %s: %s", t_name, err)
                        res = f"Error executing tool: {err!s}"
                else:
                    logger.warning("Unknown tool requested: %s", t_name)
                    res = "Tool not found."

            if t_name == "read_webpage" and isinstance(res, str):
                truncated_res = (
                    res[:1200] + "\n...[Webpage truncated to preserve context buffer]"
                )
            else:
                truncated_res = str(res)

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": truncated_res,
                }
            )

            if t_name == "add_research_note":
                _auto_verify_latest_note(emit)

    verified = get_verified_research_notes()
    if verified:
        try:
            return _finalize_report(
                user_request,
                verified,
                emit,
                max_steps,
                "Synthesizing final Markdown report...",
            )
        except Exception as err:
            logger.error("Final report generation failed: %s", err)
            emit({"type": "error", "message": f"Report generation error: {err!s}"})
            return None

    logger.warning("Research loop ended without sufficient verified findings")
    emit({"type": "error", "message": "Loop ended without sufficient findings."})
    return None


def run_agent(request: str) -> str:
    """Synchronous entry point for running the research agent."""
    report = research_agent(request, max_steps=MAX_STEPS)
    if report is None:
        raise RuntimeError("Research agent failed to produce a report.")
    return report
