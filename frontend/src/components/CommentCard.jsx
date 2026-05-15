import { useState } from "react";
import ReactMarkdown from "react-markdown";

export default function CommentCard({ markdown, findings }) {
  const [copied, setCopied] = useState(false);
  const inlineCount = (findings || []).filter((f) => f.line && f.file).length;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(markdown || "");
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {}
  };
  if (!markdown) {
    return (
      <div className="p-4 bg-gray-900 border border-gray-800 rounded text-sm text-gray-400">
        Review comment will appear here once the pipeline finishes.
      </div>
    );
  }
  return (
    <div className="bg-gray-900 border border-gray-800 rounded">
      <div className="px-4 py-2 border-b border-gray-800 flex items-center justify-between">
        <div className="text-xs uppercase text-gray-400 mono">GitHub Review Comment</div>
        <div className="flex items-center gap-3 text-xs text-gray-400">
          <span>inline candidates: <span className="mono text-gray-200">{inlineCount}</span></span>
          <button
            onClick={copy}
            className="px-2 py-1 bg-gray-800 hover:bg-gray-700 rounded text-gray-200"
          >
            {copied ? "copied!" : "copy"}
          </button>
        </div>
      </div>
      <div className="p-4 markdown">
        <ReactMarkdown>{markdown}</ReactMarkdown>
      </div>
    </div>
  );
}
