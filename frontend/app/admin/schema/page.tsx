"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Column = { name: string; type?: string; description?: string; sensitive?: boolean };
type Table = { name: string; columns: Column[] };
type Edit = { description: string; sensitive: boolean };

export default function SchemaPage() {
  const [tables, setTables] = useState<Table[]>([]);
  const [edits, setEdits] = useState<Record<string, Edit>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Table[] | { tables: Table[] }>("/admin/schema")
      .then((d) => setTables(Array.isArray(d) ? d : d.tables))
      .catch((e) => setError(e.message));
  }, []);

  const key = (t: string, c: string) => `${t}.${c}`;

  const valueOf = (t: string, col: Column): Edit =>
    edits[key(t, col.name)] ?? { description: col.description ?? "", sensitive: !!col.sensitive };

  const setEdit = (t: string, col: Column, patch: Partial<Edit>) =>
    setEdits((prev) => ({ ...prev, [key(t, col.name)]: { ...valueOf(t, col), ...patch } }));

  const save = async (t: string, col: Column) => {
    setMsg(null);
    setError(null);
    try {
      await api(`/admin/schema/${encodeURIComponent(t)}/${encodeURIComponent(col.name)}`, {
        method: "PUT",
        body: JSON.stringify(valueOf(t, col)),
      });
      setMsg(`Saved ${t}.${col.name}`);
    } catch (e: any) {
      setError(e.message);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6 p-6">
      <h1 className="text-2xl font-semibold">Schema Manager</h1>
      {msg && <p className="text-green-700">{msg}</p>}
      {error && <p className="text-red-600">{error}</p>}

      {tables.map((t) => (
        <section key={t.name} className="space-y-2">
          <h2 className="font-medium">{t.name}</h2>
          <table className="w-full bg-white text-sm">
            <thead className="bg-gray-100">
              <tr>
                <th className="border px-2 py-1 text-left">Column</th>
                <th className="border px-2 py-1 text-left">Type</th>
                <th className="border px-2 py-1 text-left">Description</th>
                <th className="border px-2 py-1 text-left">Sensitive</th>
                <th className="border px-2 py-1"></th>
              </tr>
            </thead>
            <tbody>
              {t.columns.map((col) => {
                const v = valueOf(t.name, col);
                return (
                  <tr key={col.name}>
                    <td className="border px-2 py-1 font-mono">{col.name}</td>
                    <td className="border px-2 py-1">{col.type}</td>
                    <td className="border px-2 py-1">
                      <input
                        value={v.description}
                        onChange={(e) => setEdit(t.name, col, { description: e.target.value })}
                        className="w-full rounded border p-1"
                      />
                    </td>
                    <td className="border px-2 py-1 text-center">
                      <input
                        type="checkbox"
                        checked={v.sensitive}
                        onChange={(e) => setEdit(t.name, col, { sensitive: e.target.checked })}
                      />
                    </td>
                    <td className="border px-2 py-1">
                      <button onClick={() => save(t.name, col)} className="rounded border px-2 py-1">
                        Save
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>
      ))}
    </div>
  );
}
