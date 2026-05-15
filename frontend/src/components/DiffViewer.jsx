import { useMemo, useState } from "react";

const AGENT_COLORS = {
  security: "bg-red-500",
  quality: "bg-yellow-500",
  tests: "bg-cyan-500",
  context: "bg-purple-500",
};

export default function DiffViewer({ findings }) {
  // Group findings by file
  const byFile = useMemo(() => {
    const m = {};
    for (const f of findings) {
      const file = f.file || "(unknown)";
      m[file] = m[file] || [];
      m[file].push(f);
    }
    return m;
  }, [findings]);

  const files = Object.keys(byFile);
  const [open, setOpen] = useState(() => new Set(files.slice(0, 3)));
  const [popover, setPopover] = useState(null);

  if (files.length === 0) {
    return (
      <div className="p-4 bg-gray-900 border border-gray-800 rounded text-sm text-gray-400">
        No file-level findings.
      </div>
    );
  }

  const toggle = (f) => {
    const n = new Set(open);
    n.has(f) ? n.delete(f) : n.add(f);
    setOpen(n);
  };

  return (
    <div className="bg-gray-900 border border-gray-800 rounded">
      <div className="px-4 py-2 border-b border-gray-800 text-xs uppercase text-gray-400 mono">
        Findings by file
      </div>
      <ul>
        {files.map((file) => (
          <li key={file} className="border-b border-gray-800 last:border-0">
            <button
              onClick={() => toggle(file)}
              className="w-full text-left px-4 py-2 flex items-center justify-between hover:bg-gray-800/40"
            >
              <span className="mono text-sm text-gray-200 truncate">{file}</span>
              <span className="flex gap-1">
                {byFile[file].map((f, i) => (
                  <span
                    key={i}
                    className={`w-2 h-2 rounded-full ${AGENT_COLORS[f.agent] || "bg-gray-500"}`}
                    title={`${f.agent} · ${f.type}`}
                  />
                ))}
              </span>
            </button>
            {open.has(file) && (
              <ul className="px-4 pb-3 space-y-2">
                {byFile[file].map((f) => (
                  <li
                    key={f.id}
                    onClick={() => setPopover(f)}
                    className="cursor-pointer text-sm bg-gray-950 border border-gray-800 rounded p-2 hover:border-gray-600"
                  >
                    <div className="flex items-center gap-2">
                      <span className={`w-2 h-2 rounded-full ${AGENT_COLORS[f.agent] || "bg-gray-500"}`} />
                      <span className="text-xs uppercase mono text-gray-400">{f.agent}</span>
                      {f.severity && (
                        <span className="text-xs uppercase mono text-gray-300">{f.severity}</span>
                      )}
                      <span className="text-xs text-gray-500 ml-auto mono">
                        {f.line ? `line ${f.line}` : ""}
                      </span>
                    </div>
                    <div className="text-gray-200 mt-1">{f.type}</div>
                    <div className="text-gray-400 text-xs mt-0.5 line-clamp-2">{f.description}</div>
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ul>

      {popover && (
        <div
          className="fixed inset-0 z-40 bg-black/70 flex items-center justify-center p-6"
          onClick={() => setPopover(null)}
        >
          <div
            className="bg-gray-900 border border-gray-700 rounded p-5 max-w-2xl w-full max-h-[80vh] overflow-y-auto"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-2 mb-2">
              <span className={`w-2.5 h-2.5 rounded-full ${AGENT_COLORS[popover.agent] || "bg-gray-500"}`} />
              <span className="text-xs uppercase mono text-gray-400">{popover.agent}</span>
              {popover.severity && (
                <span className="text-xs uppercase mono px-2 py-0.5 rounded bg-gray-800 text-gray-200">
                  {popover.severity}
                </span>
              )}
              <button
                className="ml-auto text-gray-400 hover:text-gray-200"
                onClick={() => setPopover(null)}
              >
                ✕
              </button>
            </div>
            <h3 className="text-lg font-bold">{popover.type}</h3>
            <div className="text-sm text-gray-400 mono mt-1">
              {popover.file} {popover.line ? `· line ${popover.line}` : ""}
            </div>
            <p className="text-gray-200 mt-3 whitespace-pre-wrap">{popover.description}</p>
            {popover.evidence && (
              <>
                <div className="text-xs uppercase text-gray-400 mt-3 mono">Evidence</div>
                <pre className="bg-gray-950 border border-gray-800 rounded p-2 mt-1 text-xs overflow-x-auto whitespace-pre-wrap">
{popover.evidence}
                </pre>
              </>
            )}
            {popover.fix && (
              <>
                <div className="text-xs uppercase text-gray-400 mt-3 mono">Fix / suggestion</div>
                <pre className="bg-gray-950 border border-gray-800 rounded p-2 mt-1 text-xs overflow-x-auto whitespace-pre-wrap">
{popover.fix}
                </pre>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
