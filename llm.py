import time
from typing import Any

from openai import APIError, OpenAI
from openai.types.chat import ChatCompletionMessage

from config import API_KEY, BASE_URL, MAX_RETRIES, MODEL, TIMEOUT
from logger import logger

# Disable SDK-level retries so our explicit retry loop logs and controls backoff.
client = OpenAI(
    base_url=BASE_URL,
    api_key=API_KEY or "not-configured",
    timeout=TIMEOUT,
    max_retries=0,
)


def call_llm(
    messages: list[dict[str, Any]],
    *,
    model: str = MODEL,
    tools: list[dict[str, Any]] | None = None,
    temperature: float | None = None,
    response_format: dict[str, Any] | None = None,
) -> ChatCompletionMessage:
    """Invoke the chat completion API with retry, backoff, timeout, and logging."""
    if not API_KEY:
        raise RuntimeError(
            "API_KEY is not configured. Set it in .env or environment variables."
        )

    request_kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
    }
    if tools is not None:
        request_kwargs["tools"] = tools
    if temperature is not None:
        request_kwargs["temperature"] = temperature
    if response_format is not None:
        request_kwargs["response_format"] = response_format

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            logger.info(
                "LLM request attempt %d/%d (model=%s)",
                attempt,
                MAX_RETRIES,
                model,
            )
            response = client.chat.completions.create(**request_kwargs)
            if not response.choices:
                raise RuntimeError("LLM returned an empty choices list.")
            logger.info("LLM request successful (attempt %d/%d)", attempt, MAX_RETRIES)
            return response.choices[0].message

        except (APIError, TimeoutError) as exc:
            logger.error(
                "LLM request failed on attempt %d/%d: %s",
                attempt,
                MAX_RETRIES,
                exc,
            )
            if attempt == MAX_RETRIES:
                logger.error("Maximum LLM retry limit (%d) reached", MAX_RETRIES)
                raise RuntimeError(
                    f"LLM request failed after {MAX_RETRIES} attempts."
                ) from exc
            wait_time = attempt * 2
            logger.info("Retrying LLM request in %d seconds...", wait_time)
            time.sleep(wait_time)

    raise RuntimeError(f"LLM request failed after {MAX_RETRIES} attempts.")
