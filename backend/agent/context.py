"""Context agent — reviews change consistency with the broader codebase."""
from __future__ import annotations

import logging
from typing import Any

from ._llm import call_claude, parse_json_array, truncate

logger = logging.getLogger("codereview.agent.context")

SYSTEM_PROMPT = """You are reviewing a code change in context of the broader codebase.

Using the codebase context provided, analyze:
- Does this change follow the existing patterns and conventions?
- Does it break any existing interfaces or contracts?
- Are there other files that might need updating (e.g. docs, types, related modules)?
- Does the change introduce inconsistency with similar code elsewhere?
- Is the naming consistent with the rest of the codebase?
- Are there performance implications at scale?

For each finding, return a JSON array with objects:
{
  "type": string (e.g. "Pattern inconsistency", "Missing update"),
  "file": string,
  "description": string,
  "recommendation": string
}

Return ONLY the JSON array.
"""


async def run_context_agent(state: dict[str, Any]) -> dict[str, Any]:
    cb = state.get("websocket_callback")
    if cb:
        await cb({"type": "agent_started", "agent": "context"})

    diff = truncate(state.get("diff", ""), 40_000)
    codebase_context = truncate(state.get("codebase_context", ""), 20_000)
    repo_context = truncate(state.get("repo_context", ""), 4_000)

    user = f"""Repository overview:
{repo_context}

Codebase context (relevant existing code retrieved via RAG):
{codebase_context}

Pull Request diff:
```diff
{diff}
```

Return ONLY the JSON array of findings."""

    findings: list[dict[str, Any]] = []
    try:
        raw = call_claude(SYSTEM_PROMPT, user)
        findings = parse_json_array(raw)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Context agent failed: %s", exc)

    if cb:
        await cb({"type": "agent_complete", "agent": "context", "findings_count": len(findings)})
    return {"context_findings": findings}
