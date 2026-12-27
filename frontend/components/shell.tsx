"use client";

import { Briefcase, Columns3, LayoutDashboard, LogOut, Settings } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { api } from "@/lib/api";
import { useStats } from "./stats";

const NAV = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/jobs", label: "Jobs", icon: Briefcase },
  { href: "/tracker", label: "Tracker", icon: Columns3 },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const { stats } = useStats();

  async function logOut() {
    await api("/auth/logout", "POST").catch(() => null);
    window.location.href = "/login";
  }

  return (
    <div className="md:flex">
      <header className="flex items-center justify-between border-b border-line px-4 py-3 md:sticky md:top-0 md:h-dvh md:w-52 md:shrink-0 md:flex-col md:items-stretch md:justify-start md:border-r md:border-b-0 md:py-5">
        <p className="font-semibold md:px-3">JobPilot</p>
        <nav
          aria-label="Main"
          className="fixed inset-x-0 bottom-0 z-10 flex border-t border-line bg-bg pb-[env(safe-area-inset-bottom)] md:static md:mt-6 md:flex-col md:gap-1 md:border-0"
        >
          {NAV.map(({ href, label, icon: Icon }) => {
            const active = href === "/" ? path === "/" : path.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={`flex flex-1 flex-col items-center gap-1 py-2 text-xs md:flex-none md:flex-row md:gap-3 md:rounded-md md:px-3 md:text-sm ${
                  active ? "font-medium text-ink md:bg-raised" : "text-ink-2 hover:text-ink"
                }`}
              >
                <Icon size={16} aria-hidden />
                {label}
              </Link>
            );
          })}
        </nav>
        <div className="flex items-center gap-3 md:mt-auto md:flex-col md:items-stretch">
          {stats?.dry_run && (
            <span className="rounded border border-line-strong px-2 py-1 text-xs text-ink-2 md:mx-3">Dry run: no emails are sent</span>
          )}
          <button onClick={logOut} className="flex items-center gap-3 text-sm text-ink-2 hover:text-ink md:px-3 md:py-2">
            <LogOut size={16} aria-hidden />
            <span className="sr-only md:not-sr-only">Log out</span>
          </button>
        </div>
      </header>
      <main className="min-w-0 flex-1 px-4 pt-5 pb-24 md:px-8 md:py-7">{children}</main>
    </div>
  );
}
