"""Shared Claude helpers for agents."""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from anthropic import Anthropic

logger = logging.getLogger("codereview.llm")

MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514")
MAX_TOKENS = int(os.getenv("CLAUDE_MAX_TOKENS", "4096"))

_client: Anthropic | None = None


def get_client() -> Anthropic:
    global _client
    if _client is None:
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        _client = Anthropic(api_key=api_key)
    return _client


def call_claude(system: str, user: str, max_tokens: int | None = None) -> str:
    client = get_client()
    msg = client.messages.create(
        model=MODEL,
        max_tokens=max_tokens or MAX_TOKENS,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    parts = []
    for block in msg.content:
        if getattr(block, "type", None) == "text":
            parts.append(block.text)
    return "".join(parts).strip()


_JSON_ARRAY_RE = re.compile(r"\[[\s\S]*\]")


def parse_json_array(text: str) -> list[dict[str, Any]]:
    """Robustly pull a JSON array out of a Claude response."""
    if not text:
        return []
    text = text.strip()
    # strip fenced code blocks
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    # try direct parse first
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return [d for d in data if isinstance(d, dict)]
    except json.JSONDecodeError:
        pass
    m = _JSON_ARRAY_RE.search(text)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
        if isinstance(data, list):
            return [d for d in data if isinstance(d, dict)]
    except json.JSONDecodeError:
        logger.warning("Could not parse JSON array from response")
    return []


def truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    head = text[: max_chars // 2]
    tail = text[-max_chars // 2 :]
    return head + "\n... [truncated " + str(len(text) - max_chars) + " chars] ...\n" + tail
