"""Gemini REST client built on async Worker fetch.

The ``google-genai`` SDK is not used: it relies on blocking calls / threads that
do not exist in Pyodide. Every call here is plain async HTTP against the
Generative Language API, authenticated with ``x-goog-api-key`` taken from the
Worker secret ``GEMINI_API_KEY``.
"""

from __future__ import annotations

import codecs
import json
import logging
from collections.abc import AsyncIterator
from typing import Any

logger = logging.getLogger(__name__)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"


class GeminiError(RuntimeError):
    """Raised when the Gemini API cannot be reached or returns an error."""


def _headers(api_key: str) -> dict[str, str]:
    if not api_key:
        raise GeminiError("GEMINI_API_KEY is not configured")
    return {
        "content-type": "application/json",
        "x-goog-api-key": api_key,
    }


def _extract_text(payload: dict[str, Any]) -> str:
    """Join the text parts of the first candidate, skipping thinking parts."""
    candidates = payload.get("candidates") or []
    if not candidates:
        return ""
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return "".join(
        str(part["text"])
        for part in parts
        if isinstance(part, dict) and part.get("text") and not part.get("thought")
    )


def _to_python(value: Any) -> Any:
    """Convert a JS object (JSProxy) returned by the runtime into Python data."""
    if isinstance(value, (dict, list)):
        return value
    to_py = getattr(value, "to_py", None)
    if callable(to_py):
        return to_py(depth=-1)
    return value


async def _post_json(action: str, api_key: str, payload: dict[str, Any]) -> dict[str, Any]:
    # Imported lazily so the module stays importable under CPython for tests.
    from workers import fetch

    response = await fetch(
        f"{GEMINI_API_BASE}/{action}",
        method="POST",
        headers=_headers(api_key),
        body=json.dumps(payload),
    )
    if response.status != 200:
        detail = await response.text()
        raise GeminiError(f"Gemini request failed ({response.status}): {detail[:300]}")
    data = _to_python(await response.json())
    if not isinstance(data, dict):
        raise GeminiError("Gemini returned an unexpected response body")
    return data


async def embed_contents(
    api_key: str,
    texts: list[str],
    *,
    task_type: str,
    dimensions: int,
    model: str,
) -> list[list[float]]:
    """Embed a batch of texts with ``:batchEmbedContents``."""
    payload = {
        "requests": [
            {
                "model": f"models/{model}",
                "content": {"parts": [{"text": text}]},
                "taskType": task_type,
                "outputDimensionality": dimensions,
            }
            for text in texts
        ]
    }
    data = await _post_json(f"models/{model}:batchEmbedContents", api_key, payload)
    embeddings = data.get("embeddings") or []
    return [list(embedding.get("values") or []) for embedding in embeddings]


async def generate_text(
    api_key: str,
    model: str,
    prompt: str,
    *,
    system_instruction: str | None = None,
    temperature: float = 0.2,
    response_mime_type: str | None = None,
    response_schema: dict[str, Any] | None = None,
) -> str:
    """Single-shot ``:generateContent`` call returning the answer text."""
    generation_config: dict[str, Any] = {"temperature": temperature}
    if response_mime_type:
        generation_config["responseMimeType"] = response_mime_type
    if response_schema:
        generation_config["responseSchema"] = response_schema

    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": generation_config,
    }
    if system_instruction:
        payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

    data = await _post_json(f"models/{model}:generateContent", api_key, payload)
    text = _extract_text(data).strip()
    if not text:
        raise GeminiError("Gemini returned an empty response")
    return text


async def generate_json(
    api_key: str,
    model: str,
    prompt: str,
    *,
    response_schema: dict[str, Any],
    temperature: float = 0.2,
) -> Any:
    """Structured output: request JSON and parse it."""
    text = await generate_text(
        api_key,
        model,
        prompt,
        temperature=temperature,
        response_mime_type="application/json",
        response_schema=response_schema,
    )
    try:
        return json.loads(text)
    except ValueError as exc:
        raise GeminiError("Gemini did not return valid JSON") from exc


async def stream_text(
    api_key: str,
    model: str,
    prompt: str,
    *,
    system_instruction: str | None = None,
    temperature: float = 0.2,
) -> AsyncIterator[str]:
    """Yield answer text fragments from ``:streamGenerateContent?alt=sse``."""
    from workers import fetch

    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature},
    }
    if system_instruction:
        payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

    response = await fetch(
        f"{GEMINI_API_BASE}/models/{model}:streamGenerateContent?alt=sse",
        method="POST",
        headers=_headers(api_key),
        body=json.dumps(payload),
    )
    if response.status != 200:
        detail = await response.text()
        raise GeminiError(f"Gemini stream failed ({response.status}): {detail[:300]}")

    body = response.body
    if body is None:
        raise GeminiError("Gemini stream returned no body")

    reader = body.getReader()
    decoder = codecs.getincrementaldecoder("utf-8")()
    buffer = ""
    while True:
        chunk = await reader.read()
        if chunk.done:
            break
        buffer += decoder.decode(chunk.value.to_bytes())
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            line = line.strip()
            if not line.startswith("data:"):
                continue
            raw = line[len("data:") :].strip()
            if not raw or raw == "[DONE]":
                continue
            try:
                text = _extract_text(json.loads(raw))
            except ValueError:
                logger.warning("Skipping malformed Gemini SSE payload")
                continue
            if text:
                yield text
