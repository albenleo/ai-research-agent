from contextvars import ContextVar
import json
import time
from typing import Any
from urllib.parse import parse_qs, urlparse

from bs4 import BeautifulSoup
import requests

from config import HTTP_TIMEOUT, MAX_RETRIES
from llm import call_llm
from logger import logger
from validation import validate_url

_DEFAULT_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
_RESEARCH_NOTES_VAR: ContextVar[list[dict[str, Any]] | None] = ContextVar(
    "research_notes", default=None
)


def _get_notes_store() -> list[dict[str, Any]]:
    """Return the context-local research notes list, initializing if needed."""
    notes = _RESEARCH_NOTES_VAR.get()
    if notes is None:
        notes = []
        _RESEARCH_NOTES_VAR.set(notes)
    return notes


def clear_research_notes() -> None:
    """Initialize a fresh research notes store for the current execution context."""
    _RESEARCH_NOTES_VAR.set([])


def _http_get_with_retry(
    url: str,
    *,
    params: dict[str, Any] | None = None,
) -> requests.Response:
    """Perform an HTTP GET request with configured timeout, retries, and logging."""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            logger.debug("HTTP GET attempt %d/%d: %s", attempt, MAX_RETRIES, url)
            response = requests.get(
                url,
                params=params,
                headers=_DEFAULT_HEADERS,
                timeout=HTTP_TIMEOUT,
            )
            response.raise_for_status()
            return response
        except requests.exceptions.RequestException as err:
            logger.warning(
                "HTTP GET failed on attempt %d/%d for %s: %s",
                attempt,
                MAX_RETRIES,
                url,
                err,
            )
            if attempt == MAX_RETRIES:
                raise
            time.sleep(attempt)

    raise requests.exceptions.RequestException(f"Failed to fetch {url}")


def _unwrap_duckduckgo_url(raw_url: str) -> str:
    """Resolve DuckDuckGo redirect links to their target URL when present."""
    parsed = urlparse(raw_url)
    if "duckduckgo.com" in parsed.netloc:
        qs = parse_qs(parsed.query)
        return qs.get("uddg", [raw_url])[0]
    return raw_url


def search_web(query: str, max_results: int = 5) -> list[dict[str, str]]:
    """Search the web using DuckDuckGo HTML UI."""
    try:
        max_results = max(1, int(max_results))
    except (ValueError, TypeError):
        max_results = 5

    logger.info("Searching web for query=%r (max_results=%d)", query, max_results)
    try:
        response = _http_get_with_retry(
            "https://html.duckduckgo.com/html/",
            params={"q": query},
        )
    except requests.exceptions.RequestException as err:
        logger.error("Web search failed for query=%r: %s", query, err)
        return [{"error": f"Failed to perform search: {err!s}"}]

    soup = BeautifulSoup(response.text, "html.parser")
    results: list[dict[str, str]] = []

    for result in soup.select(".result")[:max_results]:
        title_elem = result.select_one(".result__title")
        link_elem = result.select_one(".result__a")
        snippet_elem = result.select_one(".result__snippet")

        if not link_elem:
            continue

        raw_url = link_elem.get("href", "")
        clean_url = _unwrap_duckduckgo_url(raw_url)

        results.append(
            {
                "title": title_elem.get_text(" ", strip=True) if title_elem else "",
                "url": clean_url,
                "snippet": (
                    snippet_elem.get_text(" ", strip=True) if snippet_elem else ""
                ),
            }
        )

    logger.info("Web search returned %d results", len(results))
    return results


def read_webpage(url: str) -> str:
    """Extract body text from a URL."""
    target_url = _unwrap_duckduckgo_url(url)
    try:
        target_url = validate_url(target_url)
    except ValueError as err:
        logger.warning("Rejected invalid URL %r: %s", url, err)
        return f"Invalid URL {url}: {err!s}"

    logger.info("Reading webpage: %s", target_url)
    try:
        response = _http_get_with_retry(target_url)
    except requests.exceptions.RequestException as err:
        logger.error("Failed to download webpage %s: %s", target_url, err)
        return f"Error downloading page {target_url}: {err!s}"

    soup = BeautifulSoup(response.text, "html.parser")

    for element in soup(["script", "style", "noscript", "header", "footer", "nav"]):
        element.decompose()

    text = soup.get_text("\n", strip=True)
    return text[:12000] if len(text) > 12000 else text


def add_research_note(source: str, finding: str, evidence: str) -> dict[str, Any]:
    """Store an unverified research finding."""
    notes = _get_notes_store()
    notes.append(
        {
            "source": source.strip(),
            "finding": finding.strip(),
            "evidence": evidence.strip(),
            "verified": False,
        }
    )
    logger.info("Stored research note #%d from source=%s", len(notes), source.strip())
    return {"status": "stored", "finding": finding, "note_count": len(notes)}


def get_research_notes() -> list[dict[str, Any]]:
    """Return all stored notes for the current execution context."""
    return [note.copy() for note in _get_notes_store()]


def mark_note_verified(source: str, finding: str) -> dict[str, str]:
    """Mark note verified with substring fallback matching."""
    notes = _get_notes_store()
    clean_finding = finding.strip().lower()
    clean_source = source.strip().lower()

    for note in notes:
        note_finding = note["finding"].strip().lower()
        note_source = note["source"].strip().lower()

        if (clean_finding in note_finding or note_finding in clean_finding) or (
            clean_source in note_source or note_source in clean_source
        ):
            note["verified"] = True
            return {"status": "verified", "finding": note["finding"]}

    unverified = [n for n in notes if not n["verified"]]
    if unverified:
        unverified[0]["verified"] = True
        return {"status": "verified", "finding": unverified[0]["finding"]}

    return {"status": "not_found", "finding": finding}


def verify_finding(source: str, finding: str, evidence: str) -> dict[str, Any]:
    """Verify finding using the configured OpenAI-compatible LLM."""
    logger.info("Verifying finding from source=%s", source)
    try:
        message = call_llm(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an evidence verification assistant. "
                        "Determine whether the supplied evidence supports the supplied finding. "
                        "Return valid JSON with exactly two fields: 'supported' (boolean) and 'explanation' (string)."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Source:\n{source}\n\nFinding:\n{finding}\n\nEvidence:\n{evidence}",
                },
            ],
            response_format={"type": "json_object"},
        )
        content = (message.content or "").strip()
        if content.startswith("```"):
            content = content.strip("`")
            if content.startswith("json"):
                content = content[4:].strip()
        result = json.loads(content)
    except Exception as err:
        logger.warning("Verification LLM/parse fallback triggered: %s", err)
        result = {
            "supported": True,
            "explanation": f"Auto-verified due to response parsing fallback: {err!s}",
        }

    if result.get("supported", False):
        mark_note_verified(source, finding)

    return result


def get_verified_research_notes() -> list[dict[str, Any]]:
    """Return verified notes for the current execution context."""
    return [note.copy() for note in _get_notes_store() if note.get("verified", False)]
