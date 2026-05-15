# CodeReview AI Agent

> Multi-agent PR reviewer that posts human-quality review comments to GitHub in ~30 seconds.

## What it does

CodeReview AI listens to GitHub pull request webhooks, fans out a **LangGraph** pipeline of 4 specialist agents (Security, Quality, Tests, Codebase Context) — each powered by **Claude Sonnet 4** — and posts an aggregated, severity-ranked review back to the PR with inline comments on the most important findings. A live React dashboard streams every agent's progress over WebSocket while the review runs.

## Architecture

```
                  GitHub Webhook (pull_request: opened/synchronize)
                                       │
                                       ▼
                            ┌──────────────────────┐
                            │   FastAPI /webhook   │
                            └──────────┬───────────┘
                                       │ background task
                                       ▼
                    ┌─────────────────────────────────────┐
                    │      LangGraph: AgentState          │
                    │                                     │
                    │   fetch_context                     │
                    │   (GitHub API + ChromaDB RAG)       │
                    │              │                      │
                    │       ┌──────┼──────┬──────┐        │
                    │       ▼      ▼      ▼      ▼        │
                    │   Security Quality Tests Context    │
                    │       │      │      │      │        │
                    │       └──────┴───┬──┴──────┘        │
                    │                  ▼                  │
                    │           Summarizer                │
                    │                  │                  │
                    │                  ▼                  │
                    │           Post to GitHub            │
                    └──────────┬──────────────────────────┘
                               │ broadcasts progress
                               ▼
                       WebSocket /ws/live
                               │
                               ▼
                       React Dashboard
```

## Quick start

```bash
git clone <this repo>
cd codereview-agent
cp .env.example .env          # fill in ANTHROPIC_API_KEY + GITHUB_TOKEN
touch reviews.db              # so the bind mount creates a file, not a dir
docker compose up --build
```

Then open:

- Dashboard: <http://localhost:3000>
- API: <http://localhost:8000/health>

### Without Docker

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# Frontend (in another terminal)
cd frontend
npm install
npm run dev
```

## Setting up the GitHub webhook with ngrok

1. Install [ngrok](https://ngrok.com/download) and authenticate.
2. Start the backend (`docker compose up` or `uvicorn`).
3. In another terminal:
   ```bash
   ngrok http 8000
   ```
4. Copy the `https://xxxx.ngrok-free.app` URL ngrok prints.
5. On GitHub, go to your repo → **Settings → Webhooks → Add webhook**:
   - **Payload URL:** `https://xxxx.ngrok-free.app/webhook/github`
   - **Content type:** `application/json`
   - **Secret:** the same value you put in `GITHUB_WEBHOOK_SECRET`
   - **Events:** "Let me select individual events" → check only **Pull requests**.
6. Save. Open a PR — within seconds the dashboard will light up and a review will be posted to the PR.

## How to trigger a manual review (for demo)

If you can't expose a webhook (e.g. on stage), use the manual endpoint:

- From the dashboard click **+ Run review**, enter `owner/repo` and the PR number.
- Or via curl:
  ```bash
  curl -X POST http://localhost:8000/reviews/manual \
    -H "Content-Type: application/json" \
    -d '{"repo":"acme/demo-vulnerable-app","pr_number":1}'
  ```

## How the agents work

- **Security Agent** — Sends the unified PR diff to Claude with a security-focused system prompt covering OWASP Top 10, hardcoded secrets, SQL/command injection, IDOR, race conditions and more. Returns severity-tagged findings with CWE references and concrete fix suggestions.
- **Quality Agent** — Looks for logic bugs, unhandled errors, N+1 queries, missing input validation, unused code, and resource leaks. Returns severity-tagged findings with code suggestions.
- **Test Agent** — Identifies newly-added functions without tests, untested edge cases, and missing error-path tests. Generates concrete example test cases in the repo's language.
- **Context Agent** — Embeds and retrieves chunks of the changed files from ChromaDB (RAG) so Claude can judge the change against the existing codebase: naming, patterns, breaking changes, and missed places that should be updated.
- **Summarizer** — Aggregates all findings into a single Markdown comment with severity tables, picks the 5 most critical inline comments, and decides between `COMMENT` and `REQUEST_CHANGES`. (It never auto-approves.)

## Tech stack

| Layer | Tech |
|-------|------|
| LLM | Claude Sonnet 4 (`claude-sonnet-4-20250514`) via Anthropic SDK |
| Orchestration | LangGraph (StateGraph, parallel fan-out/fan-in) |
| API | FastAPI + uvicorn + WebSockets |
| GitHub | PyGithub + raw REST for diffs/reviews |
| RAG | ChromaDB + sentence-transformers (`all-MiniLM-L6-v2`) |
| Storage | SQLite via aiosqlite |
| Frontend | React 18, Vite, Tailwind CSS, Recharts |
| Infra | Docker Compose |

## API reference

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/webhook/github` | GitHub webhook receiver (verifies HMAC-SHA256) |
| `POST` | `/reviews/manual` | Manually trigger a review |
| `GET`  | `/reviews` | List reviews, newest first |
| `GET`  | `/reviews/{id}` | Full review detail with findings |
| `WS`   | `/ws/live` | Live agent progress stream |

## Cost & performance

- ~$0.04 per review at Sonnet 4 prices for a typical PR diff (4 parallel calls of 4–6k input tokens each).
- ~25–35s end-to-end including GitHub network round-trips.
- Reviews never auto-approve — humans stay in the loop.

---

Built at **[HACKATHON_NAME]** by **[YOUR_NAME]**.
