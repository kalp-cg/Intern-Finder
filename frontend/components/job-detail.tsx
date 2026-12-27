"use client";

import { ArrowLeft, ExternalLink } from "lucide-react";
import { useState } from "react";
import { api, useApi } from "@/lib/api";
import { dateTime, stipend } from "@/lib/format";
import { MANUAL, ROLE_LABELS, STATUS_LABELS, type JobDetail as Detail, type Status } from "@/lib/types";
import { DraftEditor } from "./draft-editor";
import { ErrorNote, Loading, Score, StatusTag } from "./ui";

export function JobDetail({ id, onBack, onChanged }: { id: number; onBack: () => void; onChanged: () => void }) {
  const { data: job, error, reload } = useApi<Detail>(`/jobs/${id}`);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();

  async function act(path: string, method: string, body?: unknown) {
    setBusy(true);
    setProblem(undefined);
    let ok = true;
    try {
      await api(path, method, body);
      onChanged();
    } catch (e) {
      ok = false;
      setProblem((e as Error).message);
    }
    await reload();
    setBusy(false);
    return ok;
  }
  const setStatus = (status: Status) => act(`/jobs/${id}`, "PATCH", { status });

  if (!job) return error ? <ErrorNote message={error} retry={reload} /> : <Loading rows={6} />;
  const waiting = job.status === "found";
  const open = waiting || job.status === "drafted" || job.status === "approved";

  return (
    <article>
      <button className="mb-4 flex items-center gap-2 text-sm text-ink-2 lg:hidden" onClick={onBack}>
        <ArrowLeft size={16} aria-hidden /> All jobs
      </button>
      <div className="flex items-start justify-between gap-6">
        <div className="min-w-0">
          <h2 className="text-xl font-semibold text-balance">{job.title}</h2>
          <p className="mt-1 text-sm text-ink-2">
            {job.company} · {job.location || "Location not listed"}
          </p>
          <p className="mt-1 text-sm text-ink-2">
            {stipend(job)}
            {job.role_type && ` · ${ROLE_LABELS[job.role_type]}`}
          </p>
        </div>
        <Score value={job.score} large />
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        {open && (
          <>
            <button className={waiting ? "btn btn-primary" : "btn"} disabled={busy} onClick={() => setStatus("sent")}>
              I applied
            </button>
            <button className="btn" disabled={busy} onClick={() => setStatus("skipped")}>
              Skip
            </button>
          </>
        )}
        {(job.status === "filtered" || job.status === "skipped") && (
          <button className="btn" disabled={busy} onClick={() => setStatus("found")}>
            Keep this job
          </button>
        )}
        {job.url && (
          <a className="btn" href={job.url} target="_blank" rel="noreferrer">
            Open job post <ExternalLink size={14} aria-hidden />
          </a>
        )}
        {MANUAL.includes(job.status) && !waiting && job.status !== "skipped" ? (
          <MoveTo job={job} disabled={busy} onMove={setStatus} />
        ) : (
          <StatusTag status={job.status} />
        )}
      </div>
      {problem && (
        <div className="mt-3">
          <ErrorNote message={problem} />
        </div>
      )}

      {(job.filter_reason || job.flags.length > 0) && (
        <ul className="mt-5 space-y-1 border-l-2 border-line-strong pl-3 text-sm text-ink-2">
          {job.filter_reason && <li>Failed your rules: {job.filter_reason}</li>}
          {job.flags.map((flag) => (
            <li key={flag}>{flag}</li>
          ))}
        </ul>
      )}

      <Section title="Why this score">
        {job.score === null ? (
          <div className="flex flex-wrap items-center gap-3 text-sm text-ink-2">
            Not scored yet.
            {open && (
              <button className="btn" disabled={busy} onClick={() => act(`/jobs/${id}/score`, "POST")}>
                {busy ? "Working" : "Score now"}
              </button>
            )}
          </div>
        ) : (
          <>
            <ol className="list-decimal space-y-1 pl-5 text-sm">
              {job.reasons.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ol>
            <p className="mt-3 text-sm text-ink-2">
              Missing skills: {job.missing_skills.length ? job.missing_skills.join(", ") : "none"}
            </p>
          </>
        )}
      </Section>

      {(job.draft || waiting) && (
        <Section title="Email">
          {job.draft ? (
            // The key loads fresh text after a save or a rewrite.
            <DraftEditor key={JSON.stringify(job.draft)} job={job} busy={busy} act={act} />
          ) : (
            <button className="btn" disabled={busy} onClick={() => act(`/jobs/${id}/draft`, "POST")}>
              {busy ? "Working" : "Write an email"}
            </button>
          )}
        </Section>
      )}

      <Section title="Job post">
        <p className="max-w-[70ch] text-sm leading-relaxed break-words whitespace-pre-line text-ink-2">{job.description}</p>
      </Section>

      <Section title="History">
        <ol className="space-y-1 text-sm">
          {job.events.map((event) => (
            <li key={event.id} className="flex gap-3">
              <time className="num shrink-0 text-xs leading-5 text-ink-3" dateTime={event.created_at}>
                {dateTime(event.created_at)}
              </time>
              {event.text}
            </li>
          ))}
        </ol>
      </Section>
    </article>
  );
}

export function MoveTo({
  job,
  onMove,
  disabled,
}: {
  job: { status: Status; title: string };
  onMove: (status: Status) => void;
  disabled?: boolean;
}) {
  return (
    <select
      aria-label={`Status of ${job.title}`}
      className="min-h-9 rounded-md border border-line-strong bg-bg px-2 text-sm"
      value={job.status}
      disabled={disabled}
      onChange={(e) => onMove(e.target.value as Status)}
    >
      {!MANUAL.includes(job.status) && <option value={job.status}>{STATUS_LABELS[job.status]}</option>}
      {MANUAL.map((status) => (
        <option key={status} value={status}>
          {STATUS_LABELS[status]}
        </option>
      ))}
    </select>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-6 border-t border-line pt-4">
      <h3 className="mb-2 text-sm font-semibold">{title}</h3>
      {children}
    </section>
  );
}
