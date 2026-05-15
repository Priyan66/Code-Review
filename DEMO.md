# Demo walkthrough

A complete script for showing CodeReview AI live in ~4 minutes.

---

## Pre-demo setup (do this BEFORE you present)

### 1. Create a demo repo on GitHub
- Name it `demo-vulnerable-app` (public).
- Add the three files in [`demo_repo/`](./demo_repo) to `main`:
  - `auth.py` — contains SQL injection (~ line 22) and weak password hashing
  - `api.py` — contains a hardcoded API key and a missing auth check
  - `utils.py` — contains an N+1 query and zero error handling

### 2. Configure the agent
```bash
cp .env.example .env
# Fill in ANTHROPIC_API_KEY and GITHUB_TOKEN (must have repo + PR scopes on the demo repo)
docker compose up --build
```

### 3. Point a webhook at your local backend
```bash
ngrok http 8000
# copy the https URL → GitHub repo → Settings → Webhooks → Add
# Payload URL: <ngrok-url>/webhook/github
# Content type: application/json
# Secret: same as GITHUB_WEBHOOK_SECRET in .env
# Events: Pull requests only
```

### 4. Pre-stage a PR branch (don't open the PR yet)
On your laptop, clone the demo repo and create a branch:
```bash
git checkout -b feat/new-endpoint
# edit api.py to add a new /admin endpoint that calls an unauthenticated query
git add . && git commit -m "feat: add admin endpoint"
git push -u origin feat/new-endpoint
```
Leave the GitHub "Open PR" page in a tab — but **don't click Create yet**.

---

## On stage — 4-minute demo

### Step 1 — The dashboard (10s)
Open <http://localhost:3000>. Show the empty review feed.
> "This is our review dashboard. Empty right now — no PRs have been reviewed."

### Step 2 — Open the PR (5s)
Switch to your GitHub tab, click **Create pull request**.

### Step 3 — Watch it run live (20–30s)
Flip back to the dashboard.
- A row slides in at the top with status `running`.
- Click the row — the right panel shows the live agent pipeline:
  - ⚡ `fetch_context` flashes green
  - 4 agents (`security`, `quality`, `tests`, `context`) light up **in parallel**
  - `summarizer` → `post_to_github` completes
> "The agents run in parallel through LangGraph. Security, quality, tests, and codebase consistency — all four are calling Claude simultaneously, which is why this finishes in under 30 seconds instead of two minutes."

### Step 4 — Show the PR on GitHub (45s)
Open the PR in a new tab.
- Show the **review comment** posted by the bot, with severity tables.
- Show the **inline comments** on `auth.py` line 22 and `api.py`:
  > "See — it caught the SQL injection. Here's the CWE, here's the exact fix in Python: use parameterised queries. And on the API key — it flagged it as a hardcoded secret with the right severity."
- Click "Files changed" to show the inline annotations sitting next to the code.

### Step 5 — Back to the dashboard (30s)
- Review row now shows status `complete` with counts.
- Show the severity chart.
- Click a finding card → the popover shows full evidence + fix.

### Step 6 — Business case (30s)
> - "Senior devs spend ~30% of their time reviewing code."
> - "This doesn't replace them. It pre-reviews every PR so by the time a human looks, the boring stuff is caught."
> - "Catches things humans miss at 2am — and it costs about 4 cents per review."

### Step 7 — Q&A prep
- **"Can it handle large PRs?"** Yes — diffs are truncated to ~60k chars with head/tail kept, and the file-content RAG uses 100-line overlapping chunks so context isn't lost.
- **"What about false positives?"** The system prompt explicitly says "only real vulnerabilities, not style issues", and severity thresholds are tunable — only HIGH/CRITICAL trigger `REQUEST_CHANGES`.
- **"GitHub vs GitLab?"** The GitHub client is a thin abstraction — about 100 lines. A GitLab adapter is a half-day's work.
- **"Cost per review?"** ~$0.04 with Sonnet 4 on a typical PR.
- **"Is it self-hosted?"** Yes — full stack runs in Docker Compose, vector DB on local disk, no third-party services beyond Anthropic + GitHub.

---

## Backup plan if the webhook misbehaves
- Use the dashboard's **+ Run review** button, or:
- `curl -X POST http://localhost:8000/reviews/manual -H 'Content-Type: application/json' -d '{"repo":"YOU/demo-vulnerable-app","pr_number":1}'`
