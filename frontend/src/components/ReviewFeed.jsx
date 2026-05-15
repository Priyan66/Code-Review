export default function ReviewFeed({ reviews, selectedId, onSelect, agentState }) {
  return (
    <div>
      <div className="px-4 py-3 border-b border-gray-800 sticky top-0 bg-gray-950 z-10">
        <div className="text-xs uppercase text-gray-400 mono">Reviews · {reviews.length}</div>
      </div>
      {reviews.length === 0 && (
        <div className="p-6 text-sm text-gray-500">No reviews yet. Open a PR or trigger one manually.</div>
      )}
      <ul>
        {reviews.map((r) => (
          <li
            key={r.id}
            className={`px-4 py-3 border-b border-gray-900 cursor-pointer hover:bg-gray-900 ${
              selectedId === r.id ? "bg-gray-900" : ""
            } ${r._new ? "animate-slidein" : ""}`}
            onClick={() => onSelect(r.id)}
          >
            <div className="flex items-center justify-between gap-2">
              <div className="text-sm mono text-gray-300 truncate">{r.repo}</div>
              <StatusBadge status={r.status} />
            </div>
            <div className="text-sm font-medium text-gray-100 mt-0.5 truncate">
              #{r.pr_number} · {r.pr_title || "(no title)"}
            </div>
            <div className="flex items-center gap-3 mt-1.5 text-xs text-gray-400 mono">
              <span className="text-red-400">S {r.security_count ?? 0}</span>
              <span className="text-yellow-400">Q {r.quality_count ?? 0}</span>
              <span className="text-cyan-400">T {r.test_count ?? 0}</span>
              <span className="text-purple-400">C {r.context_count ?? 0}</span>
              <span className="ml-auto text-gray-500">{formatTime(r.created_at)}</span>
            </div>
            {r.status === "running" && (
              <div className="mt-2 flex gap-1">
                {["fetch_context", "security", "quality", "tests", "context", "summarizer", "post_to_github"].map((a) => {
                  const s = (agentState[r.id] || {})[a];
                  return (
                    <span
                      key={a}
                      title={a}
                      className={`flex-1 h-1 rounded ${
                        s === "done" ? "bg-emerald-400" : s === "running" ? "bg-yellow-400 pulse-dot" : "bg-gray-800"
                      }`}
                    />
                  );
                })}
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

function StatusBadge({ status }) {
  const map = {
    pending: "bg-gray-700 text-gray-200",
    running: "bg-yellow-500/20 text-yellow-300 border border-yellow-500/40 pulse-dot",
    complete: "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40",
    failed: "bg-red-500/20 text-red-300 border border-red-500/40",
  };
  return (
    <span className={`text-[10px] uppercase px-2 py-0.5 rounded mono ${map[status] || map.pending}`}>
      {status}
    </span>
  );
}

function formatTime(iso) {
  if (!iso) return "";
  try {
    const d = new Date(iso);
    const diff = (Date.now() - d.getTime()) / 1000;
    if (diff < 60) return `${Math.floor(diff)}s ago`;
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
    return d.toLocaleDateString();
  } catch {
    return "";
  }
}
