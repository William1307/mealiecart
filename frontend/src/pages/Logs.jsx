import { Fragment, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getRun, getRuns } from "../api.js";
import { useLogStream } from "../ws.js";
import { LevelTag } from "./Dashboard.jsx";

function duration(run) {
  if (!run.finished_at) return "—";
  const ms = new Date(run.finished_at) - new Date(run.started_at);
  if (Number.isNaN(ms) || ms < 0) return "—";
  const mins = Math.floor(ms / 60000);
  const secs = Math.floor((ms % 60000) / 1000);
  return mins > 0 ? `${mins}m ${secs}s` : `${secs}s`;
}

const STATUS_COLOR = {
  RUNNING: "text-blue-400",
  AWAITING_REVIEW: "text-amber-400",
  AWAITING_CONFIRMATION: "text-purple-400",
  DONE: "text-emerald-400",
  ERROR: "text-red-400",
  CANCELLED: "text-gray-400",
};

export default function Logs() {
  const { logs, connected, clear } = useLogStream();
  const [expanded, setExpanded] = useState(null);

  const { data: runs, isLoading } = useQuery({
    queryKey: ["runs"],
    queryFn: () => getRuns(50),
    refetchInterval: 5000,
  });
  const { data: runDetail } = useQuery({
    queryKey: ["run", expanded],
    queryFn: () => getRun(expanded),
    enabled: expanded != null,
  });

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Logs</h1>

      <div className="overflow-hidden rounded-xl border border-gray-800">
        <table className="w-full text-sm">
          <thead className="bg-[#0e1420] text-left text-xs uppercase text-gray-500">
            <tr>
              <th className="px-3 py-2">Started</th>
              <th className="px-3 py-2">Store</th>
              <th className="px-3 py-2">Status</th>
              <th className="px-3 py-2 text-center">Items</th>
              <th className="px-3 py-2 text-center">Matched</th>
              <th className="px-3 py-2">Duration</th>
            </tr>
          </thead>
          <tbody className="bg-[#0b0f17]">
            {isLoading && (
              <tr>
                <td colSpan={6} className="px-3 py-3 text-gray-500">
                  Loading…
                </td>
              </tr>
            )}
            {!isLoading && (runs || []).length === 0 && (
              <tr>
                <td colSpan={6} className="px-3 py-3 text-gray-500">
                  No runs yet.
                </td>
              </tr>
            )}
            {(runs || []).map((run) => (
              <Fragment key={run.id}>
                <tr
                  onClick={() => setExpanded(expanded === run.id ? null : run.id)}
                  className="cursor-pointer border-b border-gray-800 hover:bg-gray-800/40"
                >
                  <td className="px-3 py-2 text-gray-300">
                    {new Date(run.started_at).toLocaleString()}
                  </td>
                  <td className="px-3 py-2 text-gray-300">{run.store_id}</td>
                  <td className={`px-3 py-2 font-semibold ${STATUS_COLOR[run.status] || "text-gray-400"}`}>
                    {run.status}
                  </td>
                  <td className="px-3 py-2 text-center text-gray-300">{run.item_count ?? "—"}</td>
                  <td className="px-3 py-2 text-center text-gray-300">{run.matched ?? "—"}</td>
                  <td className="px-3 py-2 text-gray-300">{duration(run)}</td>
                </tr>
                {expanded === run.id && (
                  <tr className="bg-black/30">
                    <td colSpan={6} className="px-3 py-3">
                      <div className="max-h-64 overflow-y-auto font-mono text-xs">
                        {(runDetail?.logs || []).map((l, i) => (
                          <div key={i} className="text-gray-300">
                            <span className="text-gray-600">
                              {new Date(l.timestamp).toLocaleTimeString()}
                            </span>{" "}
                            <LevelTag level={l.level} /> {l.message}
                          </div>
                        ))}
                        {(runDetail?.logs || []).length === 0 && (
                          <p className="text-gray-500">No log lines.</p>
                        )}
                      </div>
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>

      <div className="rounded-xl border border-gray-800 bg-[#0e1420] p-4">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-gray-300">
            Live log {connected ? "🟢" : "🔴"}
          </h2>
          <button
            onClick={clear}
            className="rounded bg-gray-800 px-2 py-1 text-xs text-gray-400 hover:bg-gray-700"
          >
            Clear
          </button>
        </div>
        <div className="max-h-80 overflow-y-auto font-mono text-xs">
          {logs.length === 0 ? (
            <p className="text-gray-500">Waiting for log events…</p>
          ) : (
            logs.map((l, i) => (
              <div key={i} className="text-gray-300">
                <span className="text-gray-600">
                  {new Date(l.timestamp).toLocaleTimeString()}
                </span>{" "}
                <LevelTag level={l.level} /> {l.message}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
