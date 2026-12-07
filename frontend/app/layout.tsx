import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";
import LogoutButton from "@/components/LogoutButton";

export const metadata: Metadata = { title: "QueryMind AI" };

const NAV = [
  { href: "/query", label: "Query" },
  { href: "/admin/guardrails", label: "Guardrails" },
  { href: "/admin/examples", label: "Examples" },
  { href: "/admin/logs", label: "Logs" },
  { href: "/admin/schema", label: "Schema" },
  { href: "/admin/config", label: "Model Config" },
];

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body suppressHydrationWarning className="bg-gray-50 text-gray-900">
        <nav className="flex flex-wrap items-center gap-4 border-b bg-white px-6 py-3">
          <span className="font-semibold">QueryMind AI</span>
          {NAV.map((n) => (
            <Link key={n.href} href={n.href} className="text-sm text-blue-700 hover:underline">
              {n.label}
            </Link>
          ))}
          <div className="ml-auto">
            <LogoutButton />
          </div>
        </nav>
        {children}
      </body>
    </html>
  );
}
