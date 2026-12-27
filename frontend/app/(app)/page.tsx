"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { AddJob } from "@/components/add-job";
import { JobRow } from "@/components/job-row";
import { useStats } from "@/components/stats";
import { ErrorNote, Loading } from "@/components/ui";
import { useApi } from "@/lib/api";
import { ago } from "@/lib/format";
import { PIPELINE, STATUS_LABELS, type Job, type Stats } from "@/lib/types";

export default function Dashboard() {
  const router = useRouter();
  const { stats, error, reload, search, searchError } = useStats();
  if (!stats) return error ? <ErrorNote message={error} retry={reload} /> : <Loading />;

  return (
    <div className="max-w-4xl">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">Dashboard</h1>
        <div className="flex gap-2">
          <AddJob onAdded={(id) => router.push(`/jobs?status=all&id=${id}`)} />
          <button className="btn btn-primary" onClick={search} disabled={stats.searching}>
            {stats.searching ? "Searching" : "Search now"}
          </button>
        </div>
      </div>
      {searchError && (
        <div className="mt-3">
          <ErrorNote message={searchError} />
        </div>
      )}

      {stats.counts.interview > 0 && <JobList title="Interviews" status="interview" version={stats.counts.interview} />}

      <ul className="mt-6 grid grid-cols-4 border-y border-line sm:grid-cols-7">
        {PIPELINE.map((status) => (
          <li key={status}>
            <Link href={`/jobs?status=${status}`} className="block px-2 py-3 hover:bg-surface">
              <span className={`num block text-2xl ${stats.counts[status] ? "" : "text-ink-3"}`}>{stats.counts[status]}</span>
              <span className="text-xs text-ink-2">{STATUS_LABELS[status]}</span>
            </Link>
          </li>
        ))}
      </ul>

      <SearchReport stats={stats} />
      {stats.counts.drafted > 0 && <JobList title="Emails to check" status="drafted" version={stats.counts.drafted} />}
      <JobList title="Best matches" status="found" version={stats.counts.found - stats.unscored} />
    </div>
  );
}

function SearchReport({ stats }: { stats: Stats }) {
  const s = stats.search;
  if (!s) {
    return <p className="mt-6 text-sm text-ink-2">No search yet. Press “Search now” to check the companies in your list.</p>;
  }
  return (
    <section className="mt-6 text-sm" aria-live="polite">
      <h2 className="font-semibold">{stats.searching ? "Searching now" : `Last search, ${ago(s.started_at)}`}</h2>
      <p className="mt-1 text-ink-2">
        Checked <span className="num">{s.checked.toLocaleString("en-IN")}</span> jobs at <span className="num">{s.companies.toLocaleString("en-IN")}</span>{" "}
        companies. New: <span className="num">{s.matched}</span> passed your rules,{" "}
        <Link className="underline underline-offset-2" href="/jobs?status=filtered">
          <span className="num">{s.filtered}</span> internships did not
        </Link>
        .
      </p>
      {s.score_problem && (
        <p className="mt-1 text-ink-2">
          Scoring: {s.score_problem}. {stats.unscored > 0 && `${stats.unscored} waiting.`}
        </p>
      )}
      {s.errors.length > 0 && (
        <details className="mt-2 text-ink-2">
          <summary>Could not check {s.errors.length} of {s.companies} companies</summary>
          <ul className="mt-1 space-y-1 pl-4">
            {s.errors.map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

/** `version` changes when there is something new to load. */
function JobList({ title, status, version }: { title: string; status: string; version: number }) {
  const { data: jobs, error, reload } = useApi<Job[]>(`/jobs?status=${status}&v=${version}`);
  return (
    <section className="mt-8">
      <h2 className="mb-2 font-semibold">{title}</h2>
      {error && <ErrorNote message={error} retry={reload} />}
      {!jobs && !error && <Loading rows={3} />}
      {jobs?.length === 0 && (
        <p className="text-sm text-ink-2">No jobs passed your rules yet. Add one by hand, or add companies to companies.yaml.</p>
      )}
      <div className="divide-y divide-line">
        {jobs?.slice(0, 6).map((job) => (
          <JobRow key={job.id} job={job} href={`/jobs?status=${status}&id=${job.id}`} />
        ))}
      </div>
    </section>
  );
}
