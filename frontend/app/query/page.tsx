"use client";

import { useState } from "react";
import { api } from "@/lib/api";

type QueryResponse = {
  status: string;
  sql: string | null;
  row_count: number;
  errors?: string[];
  columns?: string[];
  rows?: unknown[];
  nl_summary?: string | null;
  question?: string | null;
};


function cellValue(row: unknown, col: string, idx: number): unknown {
  if (Array.isArray(row)) return row[idx];
  return (row as Record<string, unknown>)[col];
}

export default function QueryPage() {
  const [question, setQuestion] = useState("");
  const [res, setRes] = useState<QueryResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const ask = async () => {
    if (!question.trim()) return;
    setLoading(true);
    setError(null);
    setRes(null);
    try {
      setRes(await api<QueryResponse>("/query", { method: "POST", body: JSON.stringify({ question }) }));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const columns = res?.columns ?? (res?.rows?.[0] ? Object.keys(res.rows[0]) : []);

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-6">
      <h1 className="text-2xl font-semibold">Ask your data</h1>

      <div className="flex gap-2">
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && ask()}
          placeholder="e.g. Which 5 order items have the highest price_usd?"
          className="flex-1 rounded border p-2"
        />
        <button onClick={ask} disabled={loading} className="rounded bg-black px-4 text-white disabled:opacity-50">
          {loading ? "Running…" : "Ask"}
        </button>
      </div>

      {error && <p className="text-red-600">{error}</p>}

      {res && (
        <div className="space-y-4">
          <p className="text-sm">
            Status: <b className={res.status === "ok" ? "text-green-700" : "text-red-700"}>{res.status}</b>
            {" · "}Rows: {res.row_count}
          </p>

          {res.errors && res.errors.length > 0 && (
            <p className="text-red-600">{Array.isArray(res.errors) ? res.errors.join("; ") : String(res.errors)}</p>
          )}

          {res.status === "clarify" && res.question && (
            <section className="rounded border border-amber-300 bg-amber-50 p-3">
              <h2 className="mb-1 text-sm font-medium">Clarification needed</h2>
              <p>Can you be more specific about "{res.question}"?</p>
            </section>
          )}

          {res.sql && (
            <section>
              <h2 className="mb-1 text-sm font-medium">SQL</h2>
              <pre className="overflow-x-auto rounded bg-white p-3 text-sm">{res.sql}</pre>
            </section>
          )}


       

                   {res.nl_summary && (
            <section>
              <h2 className="mb-1 text-sm font-medium">Summary</h2>
              <p>{res.nl_summary}</p>
            </section>
          )}


          {res.rows && res.rows.length > 0 && (
            <div className="overflow-x-auto">
                        <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="bg-gray-100 text-left">
                {columns.map((c) => (
                  <th key={c} className="border px-2 py-1">
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {res.rows?.map((r, i) => (
                <tr key={i}>
                  {columns.map((c, j) => (
                    <td key={c} className="border px-2 py-1">
                      {String(cellValue(r, c, j) ?? "")}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>

            </div>
          )}
        </div>
      )}
    </div>
  );
}
