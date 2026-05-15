import { BarChart, Bar, XAxis, YAxis, Cell, ResponsiveContainer, Tooltip } from "recharts";

const COLORS = {
  CRITICAL: "#ef4444",
  HIGH: "#f97316",
  MEDIUM: "#eab308",
  LOW: "#6b7280",
};

export default function SeverityChart({ counts }) {
  const data = ["CRITICAL", "HIGH", "MEDIUM", "LOW"].map((k) => ({
    severity: k,
    count: counts[k] || 0,
  }));
  const total = data.reduce((s, d) => s + d.count, 0);
  if (total === 0) {
    return (
      <div className="p-4 bg-gray-900 border border-gray-800 rounded text-sm text-gray-400">
        No findings to chart.
      </div>
    );
  }
  return (
    <div className="p-4 bg-gray-900 border border-gray-800 rounded">
      <div className="text-xs uppercase text-gray-400 mb-2 mono">Severity breakdown</div>
      <div style={{ width: "100%", height: 180 }}>
        <ResponsiveContainer>
          <BarChart data={data} layout="vertical" margin={{ left: 20, right: 16, top: 4, bottom: 4 }}>
            <XAxis type="number" allowDecimals={false} stroke="#6b7280" tick={{ fontSize: 11 }} />
            <YAxis type="category" dataKey="severity" stroke="#9ca3af" tick={{ fontSize: 12 }} width={80} />
            <Tooltip
              cursor={{ fill: "rgba(255,255,255,0.04)" }}
              contentStyle={{ background: "#0b1020", border: "1px solid #1f2937", borderRadius: 6 }}
            />
            <Bar dataKey="count" radius={[0, 4, 4, 0]} animationDuration={600}>
              {data.map((d) => (
                <Cell key={d.severity} fill={COLORS[d.severity]} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
