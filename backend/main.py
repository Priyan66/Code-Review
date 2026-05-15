"""CodeReview AI Agent — FastAPI entrypoint."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from agent.graph import build_graph, AgentState
from database import Database
from github_client import GitHubClient
from rag import CodebaseRAG
from websocket_manager import WebSocketManager

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s :: %(message)s")
logger = logging.getLogger("codereview")

WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET", "")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")

db = Database()
ws_manager = WebSocketManager()
rag = CodebaseRAG()
graph = build_graph()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.init()
    logger.info("CodeReview AI ready")
    yield


app = FastAPI(title="CodeReview AI Agent", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class ManualReviewBody(BaseModel):
    repo: str
    pr_number: int
    github_token: str | None = None


# ---------------------------------------------------------------------------
# Webhook signature verification
# ---------------------------------------------------------------------------
def verify_signature(payload: bytes, signature: str | None) -> bool:
    if not WEBHOOK_SECRET:
        logger.warning("No GITHUB_WEBHOOK_SECRET set; allowing unsigned webhook (dev mode)")
        return True
    if not signature or not signature.startswith("sha256="):
        return False
    mac = hmac.new(WEBHOOK_SECRET.encode(), payload, hashlib.sha256)
    expected = "sha256=" + mac.hexdigest()
    return hmac.compare_digest(expected, signature)


# ---------------------------------------------------------------------------
# Pipeline runner
# ---------------------------------------------------------------------------
async def run_review_pipeline(pr_data: dict[str, Any], token: str | None = None) -> None:
    review_id = str(uuid.uuid4())
    start = time.time()
    repo = pr_data["repo"]
    pr_number = pr_data["pr_number"]

    await db.create_review(
        review_id=review_id,
        repo=repo,
        pr_number=pr_number,
        pr_title=pr_data.get("pr_title", ""),
        pr_url=pr_data.get("pr_url", ""),
    )
    await ws_manager.broadcast({
        "type": "review_started",
        "review_id": review_id,
        "repo": repo,
        "pr_number": pr_number,
        "pr_title": pr_data.get("pr_title", ""),
    })

    async def ws_cb(message: dict[str, Any]) -> None:
        message["review_id"] = review_id
        await ws_manager.broadcast(message)

    gh = GitHubClient(token or GITHUB_TOKEN)

    state: AgentState = {
        "pr_data": pr_data,
        "diff": "",
        "files": [],
        "repo_context": "",
        "codebase_context": "",
        "security_findings": [],
        "quality_findings": [],
        "test_findings": [],
        "context_findings": [],
        "final_comment": "",
        "inline_comments": [],
        "review_event": "COMMENT",
        "review_id": review_id,
        "github_client": gh,
        "rag": rag,
        "websocket_callback": ws_cb,
    }

    try:
        final_state = await graph.ainvoke(state)
        duration = time.time() - start

        await db.complete_review(
            review_id=review_id,
            status="complete",
            duration_seconds=duration,
            security_count=len(final_state.get("security_findings", [])),
            quality_count=len(final_state.get("quality_findings", [])),
            test_count=len(final_state.get("test_findings", [])),
            context_count=len(final_state.get("context_findings", [])),
            review_event=final_state.get("review_event", "COMMENT"),
            final_comment=final_state.get("final_comment", ""),
        )
        for agent_name, findings in [
            ("security", final_state.get("security_findings", [])),
            ("quality", final_state.get("quality_findings", [])),
            ("tests", final_state.get("test_findings", [])),
            ("context", final_state.get("context_findings", [])),
        ]:
            for f in findings:
                await db.add_finding(review_id, agent_name, f)

        total = (
            len(final_state.get("security_findings", []))
            + len(final_state.get("quality_findings", []))
            + len(final_state.get("test_findings", []))
            + len(final_state.get("context_findings", []))
        )
        await ws_manager.broadcast({
            "type": "review_complete",
            "review_id": review_id,
            "duration": round(duration, 2),
            "total_issues": total,
        })
    except Exception as exc:  # noqa: BLE001
        logger.exception("Review pipeline failed: %s", exc)
        await db.fail_review(review_id, str(exc))
        await ws_manager.broadcast({
            "type": "review_failed",
            "review_id": review_id,
            "error": str(exc),
        })


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.post("/webhook/github")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: str | None = Header(default=None),
    x_github_event: str | None = Header(default=None),
):
    raw = await request.body()
    if not verify_signature(raw, x_hub_signature_256):
        raise HTTPException(status_code=401, detail="Bad signature")

    if x_github_event != "pull_request":
        return {"ok": True, "ignored": True}

    payload = json.loads(raw.decode("utf-8"))
    action = payload.get("action")
    if action not in {"opened", "synchronize", "reopened"}:
        return {"ok": True, "ignored": True, "action": action}

    pr = payload["pull_request"]
    pr_data = {
        "repo": payload["repository"]["full_name"],
        "pr_number": pr["number"],
        "pr_title": pr["title"],
        "pr_url": pr["html_url"],
        "base_sha": pr["base"]["sha"],
        "head_sha": pr["head"]["sha"],
        "author": pr["user"]["login"],
    }
    background_tasks.add_task(run_review_pipeline, pr_data)
    return {"ok": True, "queued": True}


@app.post("/reviews/manual")
async def manual_review(body: ManualReviewBody, background_tasks: BackgroundTasks):
    token = body.github_token or GITHUB_TOKEN
    if not token:
        raise HTTPException(status_code=400, detail="GitHub token required")
    gh = GitHubClient(token)
    try:
        meta = gh.get_pr_metadata(body.repo, body.pr_number)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=404, detail=f"PR not found: {exc}") from exc
    pr_data = {
        "repo": body.repo,
        "pr_number": body.pr_number,
        "pr_title": meta["title"],
        "pr_url": meta["html_url"],
        "base_sha": meta["base_sha"],
        "head_sha": meta["head_sha"],
        "author": meta["author"],
    }
    background_tasks.add_task(run_review_pipeline, pr_data, token)
    return {"ok": True, "queued": True, "repo": body.repo, "pr_number": body.pr_number}


@app.get("/reviews")
async def list_reviews():
    return await db.list_reviews()


@app.get("/reviews/{review_id}")
async def get_review(review_id: str):
    review = await db.get_review(review_id)
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    review["findings"] = await db.list_findings(review_id)
    return review


@app.get("/health")
async def health():
    return {"ok": True}


@app.websocket("/ws/live")
async def ws_live(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            # Keep connection alive; ignore inbound
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:  # noqa: BLE001
        ws_manager.disconnect(websocket)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
