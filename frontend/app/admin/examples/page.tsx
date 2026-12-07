"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Example = { id: number; question: string; sql: string; query_type?: string };
type Draft = { id?: number; question: string; sql: string; query_type: string };
const EMPTY: Draft = { question: "", sql: "", query_type: "" };

export default function ExamplesPage() {
  const [items, setItems] = useState<Example[]>([]);
  const [form, setForm] = useState<Draft>(EMPTY);
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = () =>
    api<Example[] | { examples: Example[] }>("/admin/examples")
      .then((d) => setItems(Array.isArray(d) ? d : d.examples))
      .catch((e) => setError(e.message));

  useEffect(() => {
    load();
  }, []);

  const save = async () => {
    setBusy(true);
    setError(null);
    const body = JSON.stringify({ question: form.question, sql: form.sql, query_type: form.query_type });
    try {
      if (form.id) await api(`/admin/examples/${form.id}`, { method: "PUT", body });
      else await api("/admin/examples", { method: "POST", body });
      setForm(EMPTY);
      await load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const remove = async (id: number) => {
    if (!confirm("Delete this example?")) return;
    try {
      await api(`/admin/examples/${id}`, { method: "DELETE" });
      await load();
    } catch (e: any) {
      setError(e.message);
    }
  };

  const shown = items.filter((i) => i.question.toLowerCase().includes(search.toLowerCase()));

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-6">
      <h1 className="text-2xl font-semibold">Examples Manager</h1>

      <section className="space-y-2 rounded border bg-white p-4">
        <h2 className="font-medium">{form.id ? `Edit example #${form.id}` : "Add example"}</h2>
        <input
          placeholder="Question"
          value={form.question}
          onChange={(e) => setForm({ ...form, question: e.target.value })}
          className="w-full rounded border p-2"
        />
        <textarea
          placeholder="SQL"
          value={form.sql}
          onChange={(e) => setForm({ ...form, sql: e.target.value })}
          className="w-full rounded border p-2 font-mono text-sm"
          rows={3}
        />
        <input
          placeholder="Query type (e.g. SELECT_TOPN)"
          value={form.query_type}
          onChange={(e) => setForm({ ...form, query_type: e.target.value })}
          className="w-full rounded border p-2"
        />
        <div className="flex gap-2">
          <button onClick={save} disabled={busy || !form.question || !form.sql} className="rounded bg-black px-4 py-2 text-white disabled:opacity-50">
            {form.id ? "Update" : "Add"}
          </button>
          {form.id && (
            <button onClick={() => setForm(EMPTY)} className="rounded border px-4 py-2">
              Cancel
            </button>
          )}
        </div>
      </section>

      {error && <p className="text-red-600">{error}</p>}

      <input
        placeholder="Search questions"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        className="w-full rounded border p-2"
      />

      <table className="w-full bg-white text-sm">
        <thead className="bg-gray-100">
          <tr>
            <th className="border px-2 py-1 text-left">Question</th>
            <th className="border px-2 py-1 text-left">Type</th>
            <th className="border px-2 py-1 text-left">Actions</th>
          </tr>
        </thead>
        <tbody>
          {shown.map((ex) => (
            <tr key={ex.id}>
              <td className="border px-2 py-1">{ex.question}</td>
              <td className="border px-2 py-1">{ex.query_type}</td>
              <td className="border px-2 py-1 space-x-3">
                <button onClick={() => setForm({ id: ex.id, question: ex.question, sql: ex.sql, query_type: ex.query_type ?? "" })} className="text-blue-700">
                  Edit
                </button>
                <button onClick={() => remove(ex.id)} className="text-red-700">
                  Delete
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
