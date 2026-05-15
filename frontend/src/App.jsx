import { useEffect, useMemo, useRef, useState } from "react";
import ReviewFeed from "./components/ReviewFeed.jsx";
import CommentCard from "./components/CommentCard.jsx";
import SeverityChart from "./components/SeverityChart.jsx";
import DiffViewer from "./components/DiffViewer.jsx";

const API = ""; // proxied via vite

const AGENTS = ["fetch_context", "security", "quality", "tests", "context", "summarizer", "post_to_github"];
const AGENT_LABELS = {
  fetch_context: "Fetch & Index",
  security: "Security",
  quality: "Quality",
  tests: "Test Coverage",
  context: "Codebase Context",
  summarizer: "Summarizer",
  post_to_github: "Post to GitHub",
};

export default function App() {
  const [reviews, setReviews] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [agentState, setAgentState] = useState({}); // {review_id: {agent: status}}
  const [connected, setConnected] = useState(false);
  const [manualOpen, setManualOpen] = useState(false);
  const wsRef = useRef(null);

  // Fetch reviews
  const refresh = async () => {
    try {
      const res = await fetch(`${API}/api/reviews`);
      if (res.ok) setReviews(await res.json());
    } catch (e) { /* ignore */ }
  };

  useEffect(() => {
    refresh();
    // WebSocket
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const url = `${proto}://${window.location.host}/ws/live`;
    const ws = new WebSocket(url);
    wsRef.current = ws;
    ws.onopen = () => setConnected(true);
    ws.onclose = () => setConnected(false);
    ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        handleWsMessage(msg);
      } catch {}
    };
    return () => ws.close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleWsMessage = (msg) => {
    if (msg.type === "review_started") {
      setReviews((prev) => [
        {
          id: msg.review_id,
          repo: msg.repo,
          pr_number: msg.pr_number,
          pr_title: msg.pr_title,
          status: "running",
          created_at: new Date().toISOString(),
          security_count: 0,
          quality_count: 0,
          test_count: 0,
          context_count: 0,
          _new: true,
        },
        ...prev,
      ]);
      setAgentState((s) => ({ ...s, [msg.review_id]: {} }));
    } else if (msg.type === "agent_started") {
      setAgentState((s) => ({
        ...s,
        [msg.review_id]: { ...(s[msg.review_id] || {}), [msg.agent]: "running" },
      }));
    } else if (msg.type === "agent_complete") {
      setAgentState((s) => ({
        ...s,
        [msg.review_id]: { ...(s[msg.review_id] || {}), [msg.agent]: "done" },
      }));
    } else if (msg.type === "review_complete" || msg.type === "review_failed") {
      refresh();
      if (selectedId === msg.review_id) loadDetail(msg.review_id);
    }
  };

  const loadDetail = async (id) => {
    try {
      const r = await fetch(`${API}/api/reviews/${id}`);
      if (r.ok) setDetail(await r.json());
    } catch {}
  };

  useEffect(() => {
    if (selectedId) loadDetail(selectedId);
  }, [selectedId]);

  const triggerManual = async (repo, prNumber, token) => {
    const res = await fetch(`${API}/api/reviews/manual`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ repo, pr_number: Number(prNumber), github_token: token || null }),
    });
    if (!res.ok) {
      alert("Failed: " + (await res.text()));
      return;
    }
    setManualOpen(false);
  };

  const currentRunningId = useMemo(() => {
    const r = reviews.find((x) => x.status === "running");
    return r?.id;
  }, [reviews]);

  return (
    <div className="h-screen flex flex-col bg-gray-950 text-gray-100">
      <header className="px-6 py-4 border-b border-gray-800 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded bg-gradient-to-br from-emerald-400 to-cyan-500 flex items-center justify-center font-black text-gray-900">
            CR
          </div>
          <div>
            <div className="font-bold text-lg">CodeReview AI</div>
            <div className="text-xs text-gray-400 mono">multi-agent PR reviewer · powered by Claude</div>
          </div>
        </div>
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2 text-xs">
            <span className={`w-2 h-2 rounded-full ${connected ? "bg-emerald-400" : "bg-red-500"}`} />
            <span className="text-gray-400">{connected ? "live" : "offline"}</span>
          </div>
          <button
            onClick={() => setManualOpen(true)}
            className="px-3 py-1.5 bg-emerald-500 hover:bg-emerald-400 text-gray-900 font-semibold rounded text-sm"
          >
            + Run review
          </button>
        </div>
      </header>

      <main className="flex-1 grid grid-cols-12 overflow-hidden">
        <aside className="col-span-4 border-r border-gray-800 overflow-y-auto">
          <ReviewFeed
            reviews={reviews}
            selectedId={selectedId}
            onSelect={setSelectedId}
            agentState={agentState}
          />
        </aside>
        <section className="col-span-8 overflow-y-auto p-6">
          {!detail && (
            <div className="h-full flex flex-col items-center justify-center text-gray-500">
              <div className="text-6xl mb-4">🤖</div>
              <div className="text-lg mb-1">Select a review to view details</div>
              <div className="text-sm">or trigger a new review with the button above</div>
              {currentRunningId && (
                <div className="mt-8 w-96">
                  <div className="text-xs uppercase text-gray-400 mb-2">Live pipeline</div>
                  <AgentPipeline state={agentState[currentRunningId] || {}} />
                </div>
              )}
            </div>
          )}
          {detail && <ReviewDetail detail={detail} agentState={agentState[detail.id] || {}} />}
        </section>
      </main>

      {manualOpen && <ManualModal onClose={() => setManualOpen(false)} onSubmit={triggerManual} />}
    </div>
  );
}

function AgentPipeline({ state }) {
  return (
    <div className="space-y-2">
      {AGENTS.map((a) => {
        const s = state[a];
        return (
          <div key={a} className="flex items-center gap-3 text-sm">
            <span
              className={`w-2.5 h-2.5 rounded-full ${
                s === "done" ? "bg-emerald-400" : s === "running" ? "bg-yellow-400 pulse-dot" : "bg-gray-700"
              }`}
            />
            <span className="mono text-gray-300">{AGENT_LABELS[a] || a}</span>
            <span className="ml-auto text-xs text-gray-500">{s || "pending"}</span>
          </div>
        );
      })}
    </div>
  );
}

function ReviewDetail({ detail, agentState }) {
  const counts = {
    CRITICAL: 0,
    HIGH: 0,
    MEDIUM: 0,
    LOW: 0,
  };
  for (const f of detail.findings || []) {
    const sev = (f.severity || "").toUpperCase();
    if (counts[sev] !== undefined) counts[sev] += 1;
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="text-xs mono text-gray-400">{detail.repo} · PR #{detail.pr_number}</div>
          <h2 className="text-xl font-bold">{detail.pr_title}</h2>
          {detail.pr_url && (
            <a className="text-xs text-cyan-400 underline" href={detail.pr_url} target="_blank" rel="noreferrer">
              view on GitHub →
            </a>
          )}
        </div>
        <div className="text-right text-xs text-gray-400">
          <div>status: <span className="mono">{detail.status}</span></div>
          {detail.duration_seconds != null && (
            <div>duration: <span className="mono">{Number(detail.duration_seconds).toFixed(1)}s</span></div>
          )}
          {detail.review_event && <div>event: <span className="mono">{detail.review_event}</span></div>}
        </div>
      </div>

      <div className="grid grid-cols-4 gap-3">
        <StatCard label="Security" value={detail.security_count} color="text-red-400" />
        <StatCard label="Quality" value={detail.quality_count} color="text-yellow-400" />
        <StatCard label="Tests" value={detail.test_count} color="text-cyan-400" />
        <StatCard label="Context" value={detail.context_count} color="text-purple-400" />
      </div>

      {detail.status === "running" && (
        <div className="p-4 bg-gray-900 rounded border border-gray-800">
          <div className="text-xs uppercase text-gray-400 mb-2">Live pipeline</div>
          <AgentPipeline state={agentState} />
        </div>
      )}

      <SeverityChart counts={counts} />

      <DiffViewer findings={detail.findings || []} />

      <CommentCard markdown={detail.final_comment || ""} findings={detail.findings || []} />
    </div>
  );
}

function StatCard({ label, value, color }) {
  return (
    <div className="bg-gray-900 border border-gray-800 rounded p-3">
      <div className="text-xs uppercase text-gray-400">{label}</div>
      <div className={`text-2xl font-bold mono ${color}`}>{value ?? 0}</div>
    </div>
  );
}

function ManualModal({ onClose, onSubmit }) {
  const [repo, setRepo] = useState("");
  const [prNumber, setPrNumber] = useState("");
  const [token, setToken] = useState("");
  return (
    <div className="fixed inset-0 bg-black/70 flex items-center justify-center z-50">
      <div className="bg-gray-900 border border-gray-800 rounded p-6 w-[480px]">
        <h3 className="text-lg font-bold mb-3">Trigger manual review</h3>
        <div className="space-y-3">
          <div>
            <label className="text-xs text-gray-400 mono">repo (owner/name)</label>
            <input
              value={repo}
              onChange={(e) => setRepo(e.target.value)}
              className="w-full mt-1 px-2 py-1.5 bg-gray-950 border border-gray-700 rounded mono text-sm"
              placeholder="acme/demo-vulnerable-app"
            />
          </div>
          <div>
            <label className="text-xs text-gray-400 mono">PR number</label>
            <input
              value={prNumber}
              onChange={(e) => setPrNumber(e.target.value)}
              className="w-full mt-1 px-2 py-1.5 bg-gray-950 border border-gray-700 rounded mono text-sm"
              placeholder="1"
            />
          </div>
          <div>
            <label className="text-xs text-gray-400 mono">github token (leave blank to use backend default)</label>
            <input
              value={token}
              onChange={(e) => setToken(e.target.value)}
              className="w-full mt-1 px-2 py-1.5 bg-gray-950 border border-gray-700 rounded mono text-sm"
              type="password"
              placeholder="ghp_..."
            />
          </div>
        </div>
        <div className="flex justify-end gap-2 mt-4">
          <button onClick={onClose} className="px-3 py-1.5 text-sm text-gray-400 hover:text-gray-200">cancel</button>
          <button
            onClick={() => onSubmit(repo, prNumber, token)}
            disabled={!repo || !prNumber}
            className="px-3 py-1.5 bg-emerald-500 hover:bg-emerald-400 disabled:opacity-50 text-gray-900 font-semibold rounded text-sm"
          >
            Run review
          </button>
        </div>
      </div>
    </div>
  );
}
