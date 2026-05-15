"""Test agent — finds gaps in test coverage."""
from __future__ import annotations

import logging
from typing import Any

from ._llm import call_claude, parse_json_array, truncate

logger = logging.getLogger("codereview.agent.tests")

SYSTEM_PROMPT = """You are a testing expert. Review the code changes and identify gaps in test coverage.

Analyze:
- New functions/methods added without corresponding tests
- Edge cases not covered by existing tests (null inputs, empty lists, boundary values, overflow)
- Error paths not tested (what happens when the DB is down? when the API returns 500?)
- Integration points that need mocking
- Happy path tested but sad paths missing
- Async/concurrent behavior not tested
- Security-relevant inputs not fuzz-tested

For each gap, return a JSON array with objects:
{
  "priority": "HIGH" | "MEDIUM" | "LOW",
  "type": string (e.g. "Missing unit test", "Edge case not covered"),
  "file": string,
  "target": string (the function/class that needs testing),
  "description": string (what should be tested and why),
  "example_test": string (a concrete test case in the repo's language)
}

Return ONLY the JSON array.
"""


async def run_test_agent(state: dict[str, Any]) -> dict[str, Any]:
    cb = state.get("websocket_callback")
    if cb:
        await cb({"type": "agent_started", "agent": "tests"})

    diff = truncate(state.get("diff", ""), 60_000)
    files = state.get("files", [])
    file_summary = "\n".join(
        f"- {f['filename']} (+{f.get('additions', 0)}/-{f.get('deletions', 0)})" for f in files
    )

    repo_lang = state.get("pr_data", {}).get("language") or "the repo's primary language"

    user = f"""Pull Request changed files:
{file_summary}

Primary language: {repo_lang}

Unified diff:
```diff
{diff}
```

Return ONLY the JSON array of test-coverage findings."""

    findings: list[dict[str, Any]] = []
    try:
        raw = call_claude(SYSTEM_PROMPT, user)
        findings = parse_json_array(raw)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Test agent failed: %s", exc)

    if cb:
        await cb({"type": "agent_complete", "agent": "tests", "findings_count": len(findings)})
    return {"test_findings": findings}
