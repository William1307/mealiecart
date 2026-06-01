import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  cancelRun,
  getMealplan,
  getRunStatus,
  getShoppingList,
  startRun,
} from "../api.js";
import { useLogStream } from "../ws.js";

const STATUS_COLORS = {
  IDLE: "bg-gray-600",
  RUNNING: "bg-blue-600",
  AWAITING_REVIEW: "bg-amber-600",
  AWAITING_CONFIRMATION: "bg-purple-600",
  DONE: "bg-emerald-600",
  ERROR: "bg-red-600",
  CANCELLED: "bg-gray-600",
};

function Card({ title, children, className = "" }) {
  return (
    <div className={`rounded-xl border border-gray-800 bg-[#0e1420] p-4 ${className}`}>
      {title && <h2 className="mb-3 text-sm font-semibold text-gray-300">{title}</h2>}
      {children}
    </div>
  );
}

export default function Dashboard() {
  const qc = useQueryClient();
  const { logs, connected } = useLogStream();

  const { data: status } = useQuery({
    queryKey: ["run-status"],
    queryFn: getRunStatus,
    refetchInterval: 3000,
  });
  const { data: list } = useQuery({ queryKey: ["shoppinglist"], queryFn: getShoppingList });
  const { data: mealplan } = useQuery({ queryKey: ["mealplan"], queryFn: getMealplan });

  const runMut = useMutation({
    mutationFn: startRun,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["run-status"] }),
  });
  const cancelMut = useMutation({
    mutationFn: cancelRun,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["run-status"] }),
  });

  const runStatus = status?.status || "IDLE";
  const isRunning = ["RUNNING", "AWAITING_REVIEW", "AWAITING_CONFIRMATION"].includes(runStatus);
  const lastLogs = logs.slice(-5);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Dashboard</h1>
        <div className="flex items-center gap-2">
          <button
            onClick={() => runMut.mutate()}
            disabled={isRunning || runMut.isPending}
            className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-500 disabled:opacity-40"
          >
            {isRunning ? "Running…" : "Run now"}
          </button>
          {isRunning && (
            <button
              onClick={() => cancelMut.mutate()}
              className="rounded-lg bg-red-600/80 px-4 py-2 text-sm font-semibold text-white hover:bg-red-500"
            >
              Cancel
            </button>
          )}
        </div>
      </div>

      {runMut.isError && (
        <p className="rounded-lg bg-red-900/40 px-3 py-2 text-sm text-red-300">
          {runMut.error.message}
        </p>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <Card title="Run status">
          <div className="flex items-center gap-2">
            <span
              className={`rounded-full px-3 py-1 text-xs font-semibold text-white ${
                STATUS_COLORS[runStatus] || "bg-gray-600"
              }`}
            >
              {runStatus}
            </span>
          </div>
          {status?.error && <p className="mt-2 text-xs text-red-400">{status.error}</p>}
          {runStatus === "AWAITING_REVIEW" && (
            <p className="mt-2 text-xs text-amber-300">
              {status?.flagged} item(s) need review on the Shopping List page.
            </p>
          )}
        </Card>

        <Card title="Shopping list">
          <div className="grid grid-cols-2 gap-2 text-sm">
            <Stat label="Total" value={list?.total ?? 0} />
            <Stat label="In cart" value={list?.matched ?? 0} />
            <Stat label="Flagged" value={list?.flagged ?? 0} />
            <Stat label="Skipped" value={list?.skipped ?? 0} />
          </div>
        </Card>

        <Card title="This week">
          <p className="text-3xl font-bold text-emerald-400">{mealplan?.length ?? 0}</p>
          <p className="text-xs text-gray-500">recipes planned</p>
        </Card>
      </div>

      <Card title={`Live log ${connected ? "🟢" : "🔴"}`}>
        {lastLogs.length === 0 ? (
          <p className="text-sm text-gray-500">No recent log lines.</p>
        ) : (
          <ul className="space-y-1 font-mono text-xs">
            {lastLogs.map((l, i) => (
              <li key={i} className="text-gray-300">
                <span className="text-gray-600">
                  {new Date(l.timestamp).toLocaleTimeString()}
                </span>{" "}
                <LevelTag level={l.level} /> {l.message}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function Stat({ label, value }) {
  return (
    <div>
      <p className="text-2xl font-bold">{value}</p>
      <p className="text-xs text-gray-500">{label}</p>
    </div>
  );
}

export function LevelTag({ level }) {
  const colors = {
    INFO: "text-blue-400",
    OK: "text-emerald-400",
    WARN: "text-amber-400",
    ERROR: "text-red-400",
  };
  return <span className={`font-semibold ${colors[level] || "text-gray-400"}`}>[{level}]</span>;
}
