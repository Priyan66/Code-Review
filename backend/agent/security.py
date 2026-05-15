"""Security agent — finds OWASP/security issues in PR diffs."""
from __future__ import annotations

import logging
from typing import Any

from ._llm import call_claude, parse_json_array, truncate

logger = logging.getLogger("codereview.agent.security")

SYSTEM_PROMPT = """You are an expert application security engineer specializing in code review. Analyze the provided code diff for security vulnerabilities.

Check for ALL of the following:
- OWASP Top 10 vulnerabilities (injection, broken auth, XSS, IDOR, etc.)
- Hardcoded secrets, API keys, passwords, tokens
- SQL injection (even in ORMs — check raw queries)
- Command injection
- Path traversal
- Insecure deserialization
- Missing authentication/authorization checks
- Sensitive data exposure (logging PII, unencrypted storage)
- Vulnerable dependency patterns
- Insecure direct object references
- Race conditions in concurrent code
- Memory safety issues (if C/C++/Rust)

For each finding, return a JSON array with objects:
{
  "severity": "CRITICAL" | "HIGH" | "MEDIUM" | "LOW",
  "type": string (e.g. "SQL Injection", "Hardcoded Secret"),
  "file": string (filename),
  "line": int (approximate line number in diff),
  "description": string (what the vulnerability is),
  "evidence": string (the exact code snippet, max 3 lines),
  "fix": string (concrete fix with code example),
  "cwe": string (e.g. "CWE-89")
}

Return ONLY the JSON array. Empty array if no issues found.
Be precise. Only real vulnerabilities, not style issues.
"""


async def run_security_agent(state: dict[str, Any]) -> dict[str, Any]:
    cb = state.get("websocket_callback")
    if cb:
        await cb({"type": "agent_started", "agent": "security"})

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
        logger.exception("Security agent failed: %s", exc)

    if cb:
        await cb({"type": "agent_complete", "agent": "security", "findings_count": len(findings)})
    return {"security_findings": findings}
