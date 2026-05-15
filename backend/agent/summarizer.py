"""Summarizer — aggregates findings into a GitHub review."""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("codereview.agent.summarizer")

SEV_EMOJI = {
    "CRITICAL": "🔴",
    "HIGH": "🟠",
    "MEDIUM": "🟡",
    "LOW": "⚪",
}


def _row(emoji: str, type_: str, file: str, line: Any) -> str:
    line_s = str(line) if line not in (None, "", 0) else "—"
    return f"| {emoji} | {type_ or '—'} | `{file or '—'}` | {line_s} |"


def _severity_rank(sev: str | None) -> int:
    return {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}.get((sev or "").upper(), 4)


def _build_security_table(findings: list[dict[str, Any]]) -> str:
    if not findings:
        return "_No security issues detected._"
    rows = ["| Severity | Issue | File | Line |", "|----------|-------|------|------|"]
    for f in sorted(findings, key=lambda x: _severity_rank(x.get("severity"))):
        sev = (f.get("severity") or "LOW").upper()
        rows.append(_row(f"{SEV_EMOJI.get(sev, '⚪')} {sev}", f.get("type", ""), f.get("file", ""), f.get("line")))
    return "\n".join(rows)


def _build_quality_table(findings: list[dict[str, Any]]) -> str:
    if not findings:
        return "_No quality issues detected._"
    rows = ["| Severity | Issue | File | Line |", "|----------|-------|------|------|"]
    for f in sorted(findings, key=lambda x: _severity_rank(x.get("severity"))):
        sev = (f.get("severity") or "LOW").upper()
        rows.append(_row(f"{SEV_EMOJI.get(sev, '⚪')} {sev}", f.get("type", ""), f.get("file", ""), f.get("line")))
    return "\n".join(rows)


def _build_test_table(findings: list[dict[str, Any]]) -> str:
    if not findings:
        return "_Test coverage looks adequate for this change._"
    rows = ["| Priority | Gap | File | Target |", "|----------|-----|------|--------|"]
    for f in findings:
        pr = (f.get("priority") or "LOW").upper()
        rows.append(f"| {pr} | {f.get('type', '—')} | `{f.get('file', '—')}` | `{f.get('target', '—')}` |")
    return "\n".join(rows)


def _build_context_list(findings: list[dict[str, Any]]) -> str:
    if not findings:
        return "_Change is consistent with the existing codebase._"
    parts = []
    for f in findings:
        parts.append(f"- **{f.get('type', 'Note')}** in `{f.get('file', '—')}`: {f.get('description', '')}\n  - _Recommendation:_ {f.get('recommendation', '')}")
    return "\n".join(parts)


def _gen_summary(state: dict[str, Any], total: int) -> str:
    sec = state.get("security_findings", [])
    qual = state.get("quality_findings", [])
    crit = sum(1 for f in sec if (f.get("severity") or "").upper() == "CRITICAL")
    high = sum(1 for f in sec if (f.get("severity") or "").upper() == "HIGH")
    if crit:
        return (
            f"⚠️ This PR introduces **{crit} critical** and {high} high-severity security issue(s) "
            f"that must be addressed before merge. {len(qual)} additional code-quality concern(s) noted."
        )
    if high:
        return (
            f"This PR has **{high} high-severity** security finding(s) and {len(qual)} quality issue(s). "
            "Recommend addressing these before merging."
        )
    if total == 0:
        return "Clean PR — no significant issues detected by automated review. Human review still recommended."
    return (
        f"{total} review notes across security, quality, tests, and codebase consistency. "
        "Nothing critical, but consider the suggestions below."
    )


def _select_inline_comments(state: dict[str, Any], limit: int = 5) -> list[dict[str, Any]]:
    candidates: list[tuple[int, dict[str, Any]]] = []

    for f in state.get("security_findings", []):
        rank = _severity_rank(f.get("severity"))
        candidates.append((rank, {
            "agent": "security",
            "path": f.get("file"),
            "line": f.get("line"),
            "body": (
                f"### 🔒 Security · {f.get('severity', '')} — {f.get('type', '')}\n\n"
                f"{f.get('description', '')}\n\n"
                + (f"**Evidence:**\n```\n{f.get('evidence', '')}\n```\n\n" if f.get("evidence") else "")
                + (f"**Suggested fix:**\n{f.get('fix', '')}\n\n" if f.get("fix") else "")
                + (f"_{f.get('cwe', '')}_" if f.get("cwe") else "")
            ),
        }))

    for f in state.get("quality_findings", []):
        rank = 10 + _severity_rank(f.get("severity"))
        candidates.append((rank, {
            "agent": "quality",
            "path": f.get("file"),
            "line": f.get("line"),
            "body": (
                f"### 🧹 Quality · {f.get('severity', '')} — {f.get('type', '')}\n\n"
                f"{f.get('description', '')}\n\n"
                + (f"**Evidence:**\n```\n{f.get('evidence', '')}\n```\n\n" if f.get("evidence") else "")
                + (f"**Suggestion:**\n{f.get('suggestion', '')}" if f.get("suggestion") else "")
            ),
        }))

    candidates.sort(key=lambda x: x[0])
    selected: list[dict[str, Any]] = []
    for _, c in candidates:
        if not c.get("path") or not c.get("line"):
            continue
        try:
            c["line"] = int(c["line"])
        except (TypeError, ValueError):
            continue
        if c["line"] <= 0:
            continue
        selected.append(c)
        if len(selected) >= limit:
            break
    return selected


async def run_summarizer(state: dict[str, Any]) -> dict[str, Any]:
    cb = state.get("websocket_callback")
    if cb:
        await cb({"type": "agent_started", "agent": "summarizer"})

    sec = state.get("security_findings", [])
    qual = state.get("quality_findings", [])
    tests = state.get("test_findings", [])
    ctx = state.get("context_findings", [])
    total = len(sec) + len(qual) + len(tests) + len(ctx)

    has_critical_security = any(
        (f.get("severity") or "").upper() in ("CRITICAL", "HIGH") for f in sec
    )
    review_event = "REQUEST_CHANGES" if has_critical_security else "COMMENT"

    duration = state.get("_duration_s") or "—"
    pr_data = state.get("pr_data", {})

    summary_para = _gen_summary(state, total)

    md = f"""## 🤖 CodeReview AI — Automated Review

> Reviewed by AI in {duration}s · **{total} issue{'s' if total != 1 else ''}** found
> PR: [{pr_data.get('repo', '')}#{pr_data.get('pr_number', '')}]({pr_data.get('pr_url', '')})

### Summary
{summary_para}

### 🔒 Security ({len(sec)} issue{'s' if len(sec) != 1 else ''})
{_build_security_table(sec)}

### 🧹 Code Quality ({len(qual)} issue{'s' if len(qual) != 1 else ''})
{_build_quality_table(qual)}

### 🧪 Test Coverage ({len(tests)} gap{'s' if len(tests) != 1 else ''})
{_build_test_table(tests)}

### 🧭 Codebase Consistency
{_build_context_list(ctx)}

---
*Powered by **CodeReview AI Agent** · Multi-agent pipeline · Built at [HACKATHON_NAME] by [YOUR_NAME]*
"""

    inline_comments = _select_inline_comments(state, limit=5)

    if cb:
        await cb({"type": "agent_complete", "agent": "summarizer", "findings_count": total})

    return {
        "final_comment": md,
        "inline_comments": inline_comments,
        "review_event": review_event,
    }
