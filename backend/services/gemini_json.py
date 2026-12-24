"""One place to ask Gemini for a JSON answer, optionally about a PDF."""
import base64
import json
import logging
import re
from typing import Any, Dict, Optional

import httpx

from services.gemini_client import gemini_rotator

logger = logging.getLogger(__name__)
URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"


class AIUnavailable(ValueError):
    pass


def as_object(data: Any, list_key: Optional[str]) -> Any:
    """Gemini sometimes sends the list alone, or the object inside a list."""
    if list_key and isinstance(data, list):
        return data[0] if len(data) == 1 and isinstance(data[0], dict) and list_key in data[0] else {list_key: data}
    return data


def ask_json(prompt: str, pdf: Optional[bytes] = None, timeout: float = 45, list_key: Optional[str] = None) -> Dict[str, Any]:
    key = gemini_rotator.get_active_key(task_type="heavy")
    if not key:
        raise AIUnavailable("No Gemini key is free right now. Try again in a minute.")
    parts: list = [{"text": prompt}]
    if pdf:
        parts.append({"inline_data": {"mime_type": "application/pdf", "data": base64.b64encode(pdf).decode()}})
    try:
        response = httpx.post(
            URL, headers={"x-goog-api-key": key}, timeout=timeout,
            json={"contents": [{"parts": parts}], "generationConfig": {"response_mime_type": "application/json", "temperature": 0.1}},
        )
        if response.status_code != 200:
            gemini_rotator.report_error(key, status_code=response.status_code)
            raise AIUnavailable(f"Gemini is unavailable right now (error {response.status_code}).")
        data = as_object(json.loads(response.json()["candidates"][0]["content"]["parts"][0]["text"]), list_key)
        if not isinstance(data, dict):
            raise TypeError("expected an object")
    except AIUnavailable:
        raise
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
        logger.warning("Gemini request failed: %s", type(error).__name__)
        raise AIUnavailable("Gemini did not return a usable answer. Try again.") from error
    gemini_rotator.report_success(key)
    return data


def ask_with_sources(question: str, timeout: float = 60) -> Dict[str, Any]:
    """Let Gemini search the web. Only statements that Google ties to a page are kept, each with its sources."""
    key = gemini_rotator.get_active_key(task_type="heavy")
    if not key:
        raise AIUnavailable("No Gemini key is free right now. Try again in a minute.")
    try:
        response = httpx.post(URL, headers={"x-goog-api-key": key}, timeout=timeout, json={
            "contents": [{"parts": [{"text": question}]}], "tools": [{"google_search": {}}], "generationConfig": {"temperature": 0.1}})
        if response.status_code != 200:
            gemini_rotator.report_error(key, status_code=response.status_code)
            raise AIUnavailable("The free AI search limit is used up for now. Try again later." if response.status_code == 429
                                else f"Gemini is unavailable right now (error {response.status_code}).")
        candidate = response.json()["candidates"][0]
        text = "".join(p.get("text", "") for p in candidate["content"]["parts"])
        result = sourced_lines(text, candidate.get("groundingMetadata") or {})
    except AIUnavailable:
        raise
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
        logger.warning("Gemini search failed: %s", type(error).__name__)
        raise AIUnavailable("Gemini did not return a usable answer. Try again.") from error
    gemini_rotator.report_success(key)
    return result


def sourced_lines(text: str, grounding: Dict[str, Any]) -> Dict[str, Any]:
    """The bullets of an answer, cut down to the parts that have a source."""
    sources = [{"site": c["web"].get("title") or "Source", "url": c["web"]["uri"]} for c in grounding.get("groundingChunks", [])
               if str((c.get("web") or {}).get("uri", "")).startswith("https://")]
    if len(sources) != len(grounding.get("groundingChunks", [])):  # the numbering would no longer match
        sources = []
    raw = text.encode()
    parts = [(s["segment"].get("startIndex", 0), s["segment"]["endIndex"], s.get("groundingChunkIndices") or [])
             for s in grounding.get("groundingSupports", []) if s.get("segment", {}).get("endIndex")]
    lines, start = [], 0
    for line in raw.split(b"\n"):
        end = start + len(line)
        bullet = re.match(rb"\s*(?:[*\-\xe2]|\d+\.)\s", line) or line.lstrip().startswith("•".encode())
        found = [(max(a, start), min(b, end), i) for a, b, i in parts if a < end and b > start]
        used = sorted({i for *_, indexes in found for i in indexes if i < len(sources)})
        if bullet and used:
            kept = " ".join(raw[a:b].decode(errors="ignore").strip() for a, b, _ in sorted(found))
            kept = re.sub(r"\s+", " ", re.sub(r"^[\s*•\-|]+(?=\w)", "", kept.replace("**", ""))).strip()
            if len(kept) > 12:
                lines.append({"text": kept, "sources": used})
        start = end + 1
    return {"lines": lines, "sources": sources, "searches": grounding.get("webSearchQueries") or []}


def text_list(value: Any, limit: int = 3) -> list:
    return [str(item) for item in value[:limit]] if isinstance(value, list) else []
