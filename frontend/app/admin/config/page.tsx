"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Config = {
  provider: string;
  model?: string;
  temperature: number;
  dialect: string;
  max_tokens: number;
};

const PROVIDERS = [
  { value: "ollama", label: "Ollama (local)", enabled: true },
  { value: "openai", label: "OpenAI (not implemented)", enabled: false },
  { value: "anthropic", label: "Anthropic (not implemented)", enabled: false },
] as const;

const DIALECTS = [
  { value: "tsql", label: "SQL Server (T-SQL, used in evaluation)" },
  { value: "sqlite", label: "SQLite" },
  { value: "postgresql", label: "PostgreSQL" },
  { value: "mysql", label: "MySQL" },
] as const;


export default function ConfigPage() {
  const [c, setC] = useState<Config | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api<Config>("/admin/config")
      .then(setC)
      .catch((e) => setError(e.message));
  }, []);

  const save = async () => {
    if (!c) return;
    setSaving(true);
    setMsg(null);
    setError(null);
    try {
      setC(await api<Config>("/admin/config", { method: "PUT", body: JSON.stringify(c) }));
      setMsg("Saved.");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  };

  if (!c) return <p className="p-6">{error ?? "Loading config…"}</p>;

  const field = "mt-1 w-full rounded border p-2";

  return (
    <div className="mx-auto max-w-xl space-y-4 p-6">
      <h1 className="text-2xl font-semibold">Model Config</h1>

            <label className="block text-sm font-medium">
        Provider
        <select
          value={c.provider}
          onChange={(e) => setC({ ...c, provider: e.target.value })}
          className={field}
        >
          {PROVIDERS.map((p) => (
            <option key={p.value} value={p.value} disabled={!p.enabled}>
              {p.label}
            </option>
          ))}
        </select>
      </label>

      <label className="block text-sm font-medium">
        Model
        <input value={c.model ?? ""} onChange={(e) => setC({ ...c, model: e.target.value })} className={field} />
      </label>

      <label className="block text-sm font-medium">
        Temperature (0 to 2)
        <input
          type="number"
          min={0}
          max={2}
          step={0.1}
          value={c.temperature}
          onChange={(e) => setC({ ...c, temperature: Number(e.target.value) })}
          className={field}
        />
      </label>

        <label className="block text-sm font-medium">
        Dialect
        <select
          value={c.dialect}
          onChange={(e) => setC({ ...c, dialect: e.target.value })}
          className={field}
        >
          {DIALECTS.map((d) => (
            <option key={d.value} value={d.value}>
              {d.label}
            </option>
          ))}
        </select>
      </label>


      <label className="block text-sm font-medium">
        Max tokens
        <input
          type="number"
          min={1}
          value={c.max_tokens}
          onChange={(e) => setC({ ...c, max_tokens: Number(e.target.value) })}
          className={field}
        />
      </label>

      {error && <p className="text-red-600">{error}</p>}
      {msg && <p className="text-green-700">{msg}</p>}

      <button onClick={save} disabled={saving} className="rounded bg-black px-4 py-2 text-white disabled:opacity-50">
        {saving ? "Saving…" : "Save changes"}
      </button>
    </div>
  );
}
