"use client";

import { useState } from "react";
import { useStats } from "@/components/stats";
import { ErrorNote, Loading } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { ago } from "@/lib/format";
import type { Company } from "@/lib/types";

const SHOWN = 200;

export default function SettingsPage() {
  const { stats, reload: reloadStats } = useStats();
  const [problem, setProblem] = useState<string>();

  async function pause(paused: boolean) {
    setProblem(undefined);
    try {
      await api("/autopilot", "POST", { paused });
    } catch (e) {
      setProblem((e as Error).message);
    }
    await reloadStats();
  }
  const { data: companies, error, reload } = useApi<Company[]>("/companies");
  const [query, setQuery] = useState("");
  const matches = companies?.filter((c) => `${c.name} ${c.source}`.toLowerCase().includes(query.toLowerCase())) ?? [];

  return (
    <div className="max-w-3xl">
      <h1 className="text-2xl font-semibold">Settings</h1>
      {stats && (
        <dl className="mt-5 grid grid-cols-[7rem_minmax(0,1fr)] gap-y-2 text-sm">
          <dt className="text-ink-2">Logged in as</dt>
          <dd className="break-words">{stats.email}</dd>
          <dt className="text-ink-2">Dry run</dt>
          <dd>{stats.dry_run ? "On. No emails are sent." : "Off"}</dd>
          <dt className="text-ink-2">Autopilot</dt>
          <dd>
            {!stats.autopilot.on
              ? "Off here. It runs on the server."
              : `${stats.autopilot.paused ? "Paused" : "On"}. Sent in the last 24 hours: ${stats.autopilot.sent_today}. Waiting: ${stats.autopilot.waiting}.`}
            {stats.autopilot.on && (
              <button className="btn ml-3" onClick={() => pause(!stats.autopilot.paused)}>
                {stats.autopilot.paused ? "Start sending" : "Pause sending"}
              </button>
            )}
            {problem && <ErrorNote message={problem} />}
          </dd>
          <dt className="text-ink-2">AI scoring</dt>
          <dd>{stats.llm_ready ? "Ready" : "Add LLM_API_KEY to the .env file"}</dd>
        </dl>
      )}

      <h2 className="mt-8 font-semibold">Companies {companies && <span className="num text-ink-3">{companies.length.toLocaleString("en-IN")}</span>}</h2>
      <p className="mt-1 text-sm text-ink-2">
        To add one, edit <code className="font-mono break-all">config/companies.yaml</code>. It appears here after the next search.
      </p>
      <div className="mt-3">
        {error && <ErrorNote message={error} retry={reload} />}
        {!companies && !error && <Loading />}
        {companies?.length === 0 && <p className="text-sm text-ink-2">Run your first search to load the list.</p>}
      </div>
      {companies && companies.length > 0 && (
        <input type="search" aria-label="Search companies" placeholder="Search companies" className="field" value={query} onChange={(e) => setQuery(e.target.value)} />
      )}
      <ul className="divide-y divide-line">
        {matches.slice(0, SHOWN).map((c) => (
          <li key={c.id} className="flex flex-wrap items-baseline justify-between gap-x-4 py-2 text-sm">
            <span>
              {c.name} {c.yc && <span className="ml-1 rounded border border-line-strong px-1 text-xs text-ink-2">YC</span>}
            </span>
            <span className="text-xs text-ink-3">
              {c.last_error ?? (c.last_checked_at ? `${c.source}, checked ${ago(c.last_checked_at)}` : "Not checked yet")}
            </span>
          </li>
        ))}
      </ul>
      {matches.length > SHOWN && (
        <p className="py-3 text-sm text-ink-2">
          Showing {SHOWN} of {matches.length.toLocaleString("en-IN")}. Search to find the rest.
        </p>
      )}
    </div>
  );
}
