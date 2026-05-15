"""LangGraph multi-agent pipeline."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Awaitable, Callable, TypedDict

from langgraph.graph import StateGraph, START, END

from .context import run_context_agent
from .quality import run_quality_agent
from .security import run_security_agent
from .summarizer import run_summarizer
from .tests import run_test_agent

logger = logging.getLogger("codereview.graph")


class AgentState(TypedDict, total=False):
    pr_data: dict[str, Any]
    diff: str
    files: list[dict[str, Any]]
    repo_context: str
    codebase_context: str
    security_findings: list[dict[str, Any]]
    quality_findings: list[dict[str, Any]]
    test_findings: list[dict[str, Any]]
    context_findings: list[dict[str, Any]]
    final_comment: str
    inline_comments: list[dict[str, Any]]
    review_event: str
    review_id: str
    github_client: Any
    rag: Any
    websocket_callback: Callable[[dict[str, Any]], Awaitable[None]]
    _duration_s: float
    _start: float


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------
async def fetch_context(state: AgentState) -> dict[str, Any]:
    cb = state.get("websocket_callback")
    if cb:
        await cb({"type": "agent_started", "agent": "fetch_context"})

    start = time.time()
    pr_data = state["pr_data"]
    repo_name = pr_data["repo"]
    pr_number = pr_data["pr_number"]
    head_sha = pr_data.get("head_sha")
    gh = state["github_client"]
    rag = state["rag"]

    # Network calls run in threadpool because PyGithub/requests are sync
    diff = await asyncio.to_thread(gh.get_pr_diff, repo_name, pr_number)
    files = await asyncio.to_thread(gh.get_pr_files, repo_name, pr_number)
    repo_ctx = await asyncio.to_thread(gh.get_repo_context, repo_name)

    # Fetch full file contents for changed files (skip giant or deleted)
    indexable: list[dict[str, Any]] = []
    for f in files:
        if f.get("status") == "removed":
            continue
        if f.get("changes", 0) > 5000:
            continue
        try:
            content = await asyncio.to_thread(gh.get_file_content, repo_name, f["filename"], head_sha)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Skip file content %s: %s", f["filename"], exc)
            continue
        if content:
            indexable.append({"filename": f["filename"], "content": content})

    # Index in threadpool (embedding model is sync + CPU-bound)
    if indexable:
        await asyncio.to_thread(rag.index_repo, repo_name, indexable)

    # Build a query for RAG: filenames + first 1500 chars of diff
    rag_query = "Changed files: " + ", ".join(f["filename"] for f in files) + "\n\n" + diff[:1500]
    codebase_context = await asyncio.to_thread(rag.get_relevant_context, repo_name, rag_query, 6)

    repo_context_text = (
        f"Description: {repo_ctx.get('description', '')}\n"
        f"Primary language: {repo_ctx.get('language', '')}\n"
        f"Topics: {', '.join(repo_ctx.get('topics', []))}\n\n"
        f"README excerpt:\n{repo_ctx.get('readme', '')[:3000]}"
    )

    if cb:
        await cb({
            "type": "agent_complete",
            "agent": "fetch_context",
            "findings_count": len(files),
        })

    return {
        "diff": diff,
        "files": files,
        "repo_context": repo_context_text,
        "codebase_context": codebase_context,
        "_start": start,
    }


async def aggregate_and_summarize(state: AgentState) -> dict[str, Any]:
    # set duration so far for the summary
    start = state.get("_start") or time.time()
    elapsed = round(time.time() - start, 1)
    enriched = dict(state)
    enriched["_duration_s"] = elapsed
    return await run_summarizer(enriched)


async def post_to_github(state: AgentState) -> dict[str, Any]:
    cb = state.get("websocket_callback")
    if cb:
        await cb({"type": "agent_started", "agent": "post_to_github"})

    gh = state["github_client"]
    pr_data = state["pr_data"]
    repo_name = pr_data["repo"]
    pr_number = pr_data["pr_number"]
    head_sha = pr_data.get("head_sha", "")
    inline = state.get("inline_comments", []) or []
    body = state.get("final_comment", "")
    event = state.get("review_event", "COMMENT")

    try:
        await asyncio.to_thread(
            gh.create_review,
            repo_name,
            pr_number,
            head_sha,
            inline,
            body,
            event,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Failed to post review to GitHub: %s", exc)

    if cb:
        await cb({"type": "agent_complete", "agent": "post_to_github", "findings_count": len(inline)})
    return {}


# ---------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------
def build_graph():
    builder = StateGraph(AgentState)

    builder.add_node("fetch_context", fetch_context)
    builder.add_node("security_agent", run_security_agent)
    builder.add_node("quality_agent", run_quality_agent)
    builder.add_node("test_agent", run_test_agent)
    builder.add_node("context_agent", run_context_agent)
    builder.add_node("aggregate", aggregate_and_summarize)
    builder.add_node("post_to_github", post_to_github)

    builder.add_edge(START, "fetch_context")

    # Parallel fan-out
    builder.add_edge("fetch_context", "security_agent")
    builder.add_edge("fetch_context", "quality_agent")
    builder.add_edge("fetch_context", "test_agent")
    builder.add_edge("fetch_context", "context_agent")

    # Fan-in (LangGraph waits for all parents before running)
    builder.add_edge("security_agent", "aggregate")
    builder.add_edge("quality_agent", "aggregate")
    builder.add_edge("test_agent", "aggregate")
    builder.add_edge("context_agent", "aggregate")

    builder.add_edge("aggregate", "post_to_github")
    builder.add_edge("post_to_github", END)

    return builder.compile()
