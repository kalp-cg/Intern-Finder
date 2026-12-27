"use client";

import Link from "next/link";
import { useState } from "react";
import { MoveTo } from "@/components/job-detail";
import { useStats } from "@/components/stats";
import { ErrorNote, Loading, Score } from "@/components/ui";
import { api, useApi } from "@/lib/api";
import { PIPELINE, STATUS_LABELS, type Job, type Status } from "@/lib/types";

const APPLIED: Status[] = ["sent", "replied", "interview", "rejected"];

export default function Tracker() {
  const { data: jobs, error, reload } = useApi<Job[]>(`/jobs?status=${PIPELINE.join(",")}`);
  const { reload: reloadStats } = useStats();
  const [problem, setProblem] = useState<string>();

  async function move(id: number, status: Status) {
    setProblem(undefined);
    try {
      await api(`/jobs/${id}`, "PATCH", { status });
    } catch (e) {
      setProblem((e as Error).message);
    }
    reload();
    reloadStats();
  }

  return (
    <div>
      <h1 className="text-2xl font-semibold">Tracker</h1>
      <p className="mt-1 text-sm text-ink-2">Where every application stands. Use the menu on a card to move it.</p>
      <div className="mt-4 space-y-3">
        {(error || problem) && <ErrorNote message={(error ?? problem)!} retry={error ? reload : undefined} />}
        {!jobs && !error && <Loading />}
      </div>
      {jobs && (
        <div className="mt-2 flex snap-x gap-3 overflow-x-auto pb-4" tabIndex={0} role="region" aria-label="Application board">
          {PIPELINE.map((status) => {
            const column = jobs.filter((job) => job.status === status);
            return (
              <section key={status} className="min-w-40 max-w-60 flex-1 snap-start">
                <h2 className="flex justify-between border-b border-line-strong pb-2 text-sm font-medium">
                  {STATUS_LABELS[status]} <span className="num text-ink-3">{column.length}</span>
                </h2>
                <ul className="mt-2 space-y-2">
                  {column.map((job) => (
                    <li key={job.id} className="rounded-md border border-line bg-surface p-3">
                      <Link href={`/jobs?status=${status}&id=${job.id}`} className="flex gap-2 hover:underline">
                        <span className="min-w-0 flex-1 text-sm font-medium">{job.title}</span>
                        <Score value={job.score} />
                      </Link>
                      <p className="mt-1 truncate text-xs text-ink-2">{job.company}</p>
                      {APPLIED.includes(status) && (
                        <p className="mt-1 text-xs text-ink-3">{job.applied_via === "form" ? "Applied by you" : "Sent by email"}</p>
                      )}
                      <div className="mt-2">
                        <MoveTo job={job} onMove={(next) => move(job.id, next)} />
                      </div>
                    </li>
                  ))}
                </ul>
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
