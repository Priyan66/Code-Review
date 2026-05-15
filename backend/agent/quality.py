"""Quality agent — finds bugs, logic issues, and engineering smells."""
from __future__ import annotations

import logging
from typing import Any

from ._llm import call_claude, parse_json_array, truncate

logger = logging.getLogger("codereview.agent.quality")

SYSTEM_PROMPT = """You are a senior software engineer performing a thorough code quality review. Analyze the provided code diff.

Check for:
- Logic bugs and off-by-one errors
- Null/undefined reference risks
- Unhandled error cases and missing error handling
- Infinite loops or recursion without base cases
- N+1 database query patterns
- Memory leaks (unclosed resources, event listeners)
- Race conditions and thread safety issues
- Dead code and unused variables/imports
- Functions that are too long or do too many things
- Duplicated logic that should be abstracted
- Wrong data structure choices (O(n) where O(1) possible)
- Missing input validation
- Inconsistent state management
- API breaking changes

For each finding, return a JSON array with objects:
{
  "severity": "HIGH" | "MEDIUM" | "LOW",
  "type": string (e.g. "Unhandled Exception", "N+1 Query"),
  "file": string,
  "line": int,
  "description": string,
  "evidence": string (code snippet),
  "suggestion": string (how to fix it, with code if helpful)
}

Return ONLY the JSON array.
"""


async def run_quality_agent(state: dict[str, Any]) -> dict[str, Any]:
    cb = state.get("websocket_callback")
    if cb:
        await cb({"type": "agent_started", "agent": "quality"})

    diff = truncate(state.get("diff", ""), 60_000)
    files = state.get("files", [])
    file_summary = "\n".join(
        f"- {f['filename']} (+{f.get('additions', 0)}/-{f.get('deletions', 0)})" for f in files
    )

    user = f"""Pull Request changed files:
{file_summary}

Unified diff:
```diff
{diff}
```

Return ONLY the JSON array of findings."""

    findings: list[dict[str, Any]] = []
    try:
        raw = call_claude(SYSTEM_PROMPT, user)
        findings = parse_json_array(raw)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Quality agent failed: %s", exc)

    if cb:
        await cb({"type": "agent_complete", "agent": "quality", "findings_count": len(findings)})
    return {"quality_findings": findings}
