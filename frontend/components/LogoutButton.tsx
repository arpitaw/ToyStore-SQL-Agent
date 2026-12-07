"use client";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function LogoutButton() {
  async function handleLogout() {
    await fetch(`${API_URL}/auth/logout`, {
      method: "POST",
      credentials: "include",
    });
    window.location.href = "/admin/login";
  }

  return (
    <button
      onClick={handleLogout}
      style={{
        background: "none",
        border: "1px solid #d1d5db",
        borderRadius: 6,
        padding: "4px 10px",
        color: "#374151",
        cursor: "pointer",
      }}
    >
      Logout
    </button>
  );
}
