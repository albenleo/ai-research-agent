from urllib.parse import urlparse

from config import MAX_TOPIC_LENGTH


def validate_topic(topic: str, max_length: int = MAX_TOPIC_LENGTH) -> str:
    """Validate and normalize a user research topic or chat prompt."""
    if not topic or not isinstance(topic, str):
        raise ValueError("Topic cannot be empty.")

    cleaned = topic.strip()
    if not cleaned:
        raise ValueError("Topic cannot be empty.")

    if len(cleaned) > max_length:
        raise ValueError(
            f"Topic is too long ({len(cleaned)} characters; max {max_length})."
        )

    return cleaned


def validate_url(url: str) -> str:
    """Validate that a URL is an HTTP or HTTPS web address."""
    if not url or not isinstance(url, str):
        raise ValueError("URL cannot be empty.")

    cleaned = url.strip()
    if cleaned.startswith("//"):
        cleaned = "https:" + cleaned

    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"Invalid HTTP/HTTPS URL: {url!r}")

    return cleaned
