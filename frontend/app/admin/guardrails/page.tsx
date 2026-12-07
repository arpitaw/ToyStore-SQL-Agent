"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Guardrails = {
  allow_select: boolean;
  allow_insert: boolean;
  allow_update: boolean;
  allow_delete: boolean;
  allow_drop: boolean;
  allow_alter: boolean;
  allow_truncate: boolean;
  allow_joins: boolean;
  allow_aggregates: boolean;
  max_rows: number;
  allowed_table_prefixes: string[];
};

const TOGGLES: { key: keyof Guardrails; label: string }[] = [
  { key: "allow_select", label: "SELECT" },
  { key: "allow_insert", label: "INSERT" },
  { key: "allow_update", label: "UPDATE" },
  { key: "allow_delete", label: "DELETE" },
  { key: "allow_drop", label: "DROP" },
  { key: "allow_alter", label: "ALTER" },
  { key: "allow_truncate", label: "TRUNCATE" },
  { key: "allow_joins", label: "JOINs" },
  { key: "allow_aggregates", label: "Aggregates" },
];

export default function GuardrailsPage() {
  const [g, setG] = useState<Guardrails | null>(null);
  const [tag, setTag] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    api<Guardrails>("/admin/guardrails")
      .then(setG)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const update = <K extends keyof Guardrails>(key: K, value: Guardrails[K]) => {
    setG((prev) => (prev ? { ...prev, [key]: value } : prev));
    setSaved(false);
  };

  const addTag = () => {
    const t = tag.trim();
    if (!t || !g || g.allowed_table_prefixes.includes(t)) return;
    update("allowed_table_prefixes", [...g.allowed_table_prefixes, t]);
    setTag("");
  };

  const save = async () => {
    if (!g) return;
    setSaving(true);
    setError(null);
    try {
      const res = await api<Guardrails>("/admin/guardrails", {
        method: "PUT",
        body: JSON.stringify(g),
      });
      setG(res);
      setSaved(true);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <p className="p-6">Loading guardrails…</p>;
  if (!g) return <p className="p-6 text-red-600">{error ?? "Failed to load."}</p>;

  return (
    <div className="mx-auto max-w-2xl space-y-6 p-6">
      <h1 className="text-2xl font-semibold">Guardrails Config</h1>

      <section className="grid grid-cols-2 gap-3">
        {TOGGLES.map(({ key, label }) => (
          <label key={key} className="flex items-center justify-between rounded border p-3">
            <span>{label}</span>
            <input
              type="checkbox"
              checked={g[key] as boolean}
              onChange={(e) => update(key, e.target.checked as never)}
            />
          </label>
        ))}
      </section>

      <section>
        <label className="block text-sm font-medium">Max rows (1–10000)</label>
        <input
          type="number"
          min={1}
          max={10000}
          value={g.max_rows}
          onChange={(e) => update("max_rows", Number(e.target.value))}
          className="mt-1 w-40 rounded border p-2"
        />
      </section>

      <section>
        <label className="block text-sm font-medium">
          Allowed table prefixes (empty = no restriction)
        </label>
        <div className="mt-2 flex flex-wrap gap-2">
          {g.allowed_table_prefixes.map((p) => (
            <span key={p} className="flex items-center gap-1 rounded-full bg-gray-200 px-3 py-1 text-sm">
              {p}
              <button
                onClick={() =>
                  update("allowed_table_prefixes", g.allowed_table_prefixes.filter((x) => x !== p))
                }
                aria-label={`Remove ${p}`}
              >
                ×
              </button>
            </span>
          ))}
        </div>
        <div className="mt-2 flex gap-2">
          <input
            value={tag}
            onChange={(e) => setTag(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addTag())}
            placeholder="e.g. order_items"
            className="rounded border p-2"
          />
          <button onClick={addTag} className="rounded border px-3">Add</button>
        </div>
      </section>

      {error && <p className="text-red-600">{error}</p>}
      {saved && <p className="text-green-600">Saved.</p>}

      <button
        onClick={save}
        disabled={saving}
        className="rounded bg-black px-4 py-2 text-white disabled:opacity-50"
      >
        {saving ? "Saving…" : "Save changes"}
      </button>
    </div>
  );
}
