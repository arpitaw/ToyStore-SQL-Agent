"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type Log = {
  id?: number;
  timestamp?: string;
  question: string;
  sql?: string;
  status: string;
  row_count?: number;
  errors?: string[] | string;
};

export default function LogsPage() {
  const [logs, setLogs] = useState<Log[]>([]);
  const [status, setStatus] = useState("all");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api<Log[] | { logs: Log[] }>("/admin/logs")
      .then((d) => setLogs(Array.isArray(d) ? d : d.logs))
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const shown = status === "all" ? logs : logs.filter((l) => l.status === status);

  return (
    <div className="mx-auto max-w-5xl space-y-6 p-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Query Logs</h1>
        <a href={`${BASE}/admin/logs/export`} className="rounded border bg-white px-3 py-2 text-sm">
          Export
        </a>
      </div>

      <select value={status} onChange={(e) => setStatus(e.target.value)} className="rounded border p-2">
        <option value="all">All statuses</option>
        <option value="ok">ok</option>
        <option value="clarify">clarify</option>
        <option value="rejected">rejected</option>
        <option value="error">error</option>
      </select>

      {loading && <p>Loading logs…</p>}
      {error && <p className="text-red-600">{error}</p>}

      <table className="w-full bg-white text-sm">
        <thead className="bg-gray-100">
          <tr>
            <th className="border px-2 py-1 text-left">Time</th>
            <th className="border px-2 py-1 text-left">Question</th>
            <th className="border px-2 py-1 text-left">Status</th>
            <th className="border px-2 py-1 text-left">Rows</th>
            <th className="border px-2 py-1 text-left">SQL</th>
          </tr>
        </thead>
        <tbody>
          {shown.map((l, i) => (
            <tr key={l.id ?? i} className="align-top">
              <td className="border px-2 py-1 whitespace-nowrap">{l.timestamp ?? ""}</td>
              <td className="border px-2 py-1">{l.question}</td>
              <td className="border px-2 py-1">{l.status}</td>
              <td className="border px-2 py-1">{l.row_count ?? ""}</td>
              <td className="border px-2 py-1">
                <pre className="whitespace-pre-wrap font-mono text-xs">{l.sql ?? ""}</pre>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
