"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const styles = {
  page: {
    display: "flex",
    justifyContent: "center",
    padding: "60px 16px",
  },
  card: {
    width: "100%",
    maxWidth: 380,
    padding: 28,
    border: "1px solid #e5e7eb",
    borderRadius: 12,
    boxShadow: "0 4px 16px rgba(0,0,0,0.06)",
    background: "#fff",
  },
  title: { margin: "0 0 4px", fontSize: 24, fontWeight: 700 },
  subtitle: { margin: "0 0 24px", color: "#6b7280", fontSize: 14 },
  label: {
    display: "block",
    marginBottom: 16,
    fontSize: 14,
    fontWeight: 600,
    color: "#374151",
  },
  input: {
    display: "block",
    width: "100%",
    boxSizing: "border-box" as const,
    marginTop: 6,
    padding: "10px 12px",
    fontSize: 15,
    border: "1px solid #d1d5db",
    borderRadius: 8,
    color: "#111827",
    background: "#fff",
  },
  button: {
    width: "100%",
    padding: "11px 12px",
    fontSize: 15,
    fontWeight: 600,
    color: "#fff",
    background: "#111827",
    border: "none",
    borderRadius: 8,
    cursor: "pointer",
  },
  error: {
    marginTop: 16,
    padding: "10px 12px",
    fontSize: 14,
    color: "#991b1b",
    background: "#fee2e2",
    borderRadius: 8,
  },
};

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await fetch(`${API_URL}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ username, password }),
      });
      if (res.status === 401) {
        setError("Invalid username or password.");
      } else if (!res.ok) {
        setError("Login failed. Please try again.");
      } else {
        router.push("/admin/schema");
      }
    } catch {
      setError("Cannot reach the server. Is the backend running?");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main style={styles.page}>
      <div style={styles.card}>
        <h1 style={styles.title}>Admin login</h1>
        <p style={styles.subtitle}>Sign in to manage QueryMind AI.</p>

        <form onSubmit={handleSubmit}>
          <label style={styles.label}>
            Username
            <input
              style={styles.input}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              required
            />
          </label>

          <label style={styles.label}>
            Password
            <input
              style={styles.input}
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              required
            />
          </label>

          <button type="submit" style={styles.button} disabled={loading}>
            {loading ? "Signing in..." : "Sign in"}
          </button>

          {error && <p role="alert" style={styles.error}>{error}</p>}
        </form>
      </div>
    </main>
  );
}
