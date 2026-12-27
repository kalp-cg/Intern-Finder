"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { AddJob } from "@/components/add-job";
import { JobDetail } from "@/components/job-detail";
import { JobRow } from "@/components/job-row";
import { useStats } from "@/components/stats";
import { ErrorNote, Loading } from "@/components/ui";
import { useApi } from "@/lib/api";
import { ROLE_LABELS, STATUS_LABELS, type Job, type Status } from "@/lib/types";

const TABS = ["found", "drafted", "approved", "filtered", "skipped", "all"];

export default function JobsPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Jobs />
    </Suspense>
  );
}

function Jobs() {
  const router = useRouter();
  const params = useSearchParams();
  const { stats, reload: reloadStats } = useStats();
  const status = params.get("status") ?? "found";
  const id = Number(params.get("id")) || null;

  function link(changes: Record<string, string | null>) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) value ? next.set(key, value) : next.delete(key);
    return `/jobs?${next}`;
  }

  const query = new URLSearchParams({ role: params.get("role") ?? "", q: params.get("q") ?? "" });
  if (status !== "all") query.set("status", status);
  const { data: jobs, error, reload } = useApi<Job[]>(`/jobs?${query}`);

  function changed() {
    reload();
    reloadStats();
  }

  const tabs = TABS.includes(status) ? TABS : [...TABS, status];
  return (
    <div>
      <div className={`flex items-center justify-between gap-3 ${id ? "max-lg:hidden" : ""}`}>
        <h1 className="text-2xl font-semibold">Jobs</h1>
        <AddJob
          onAdded={(newId) => {
            changed();
            router.push(`/jobs?status=all&id=${newId}`);
          }}
        />
      </div>
      <div className="mt-4 lg:grid lg:grid-cols-[22rem_1fr] lg:gap-8">
        <div className={id ? "max-lg:hidden" : ""}>
          <nav aria-label="Job status" className="flex flex-wrap gap-x-4 border-b border-line">
            {tabs.map((tab) => (
              <Link
                key={tab}
                href={link({ status: tab, id: null })}
                aria-current={tab === status ? "page" : undefined}
                className={`-mb-px border-b-2 pb-2 text-sm ${tab === status ? "border-accent font-medium" : "border-transparent text-ink-2 hover:text-ink"}`}
              >
                {tab === "all" ? "All" : STATUS_LABELS[tab as Status]}{" "}
                {tab !== "all" && <span className="num text-xs text-ink-3">{stats?.counts[tab as Status]}</span>}
              </Link>
            ))}
          </nav>
          <div className="my-3 flex gap-2">
            <input
              type="search"
              aria-label="Search jobs"
              placeholder="Search"
              className="field"
              defaultValue={params.get("q") ?? ""}
              onChange={(e) => router.replace(link({ q: e.target.value }), { scroll: false })}
            />
            <select
              aria-label="Role"
              className="rounded-md border border-line-strong bg-bg px-2 text-sm"
              value={params.get("role") ?? ""}
              onChange={(e) => router.replace(link({ role: e.target.value }), { scroll: false })}
            >
              <option value="">All roles</option>
              {Object.entries(ROLE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          {error && <ErrorNote message={error} retry={reload} />}
          {!jobs && !error && <Loading />}
          {jobs?.length === 0 && <p className="py-6 text-sm text-ink-2">No jobs here.</p>}
          <div className="divide-y divide-line lg:max-h-[calc(100dvh-13rem)] lg:overflow-y-auto">
            {jobs?.map((job) => (
              <JobRow key={job.id} job={job} href={link({ id: String(job.id) })} selected={job.id === id} />
            ))}
          </div>
        </div>
        <div className={`min-w-0 ${id ? "" : "max-lg:hidden"}`}>
          {id ? (
            <JobDetail key={id} id={id} onChanged={changed} onBack={() => router.push(link({ id: null }))} />
          ) : (
            <p className="pt-16 text-sm text-ink-3">Choose a job to see why it fits.</p>
          )}
        </div>
      </div>
    </div>
  );
}
