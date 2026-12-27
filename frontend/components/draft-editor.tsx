"use client";

import { useState } from "react";
import { useStats } from "./stats";
import type { JobDetail } from "@/lib/types";

export function DraftEditor({
  job,
  busy,
  act,
}: {
  job: JobDetail;
  busy: boolean;
  act: (path: string, method: string, body?: unknown) => Promise<boolean>;
}) {
  const draft = job.draft!;
  const [to, setTo] = useState(draft.to_email ?? "");
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const [resume, setResume] = useState(draft.attach_resume);
  const [tested, setTested] = useState(false);
  const { stats } = useStats();
  const path = `/jobs/${job.id}/draft`;
  const approved = job.status === "approved";
  const editable = !draft.sent_at && (approved || job.status === "drafted");
  const changed = to !== (draft.to_email ?? "") || subject !== draft.subject || body !== draft.body || resume !== draft.attach_resume;
  const save = (approve: boolean) => act(path, "PUT", { to_email: to, subject, body, attach_resume: resume, approve });
  async function send() {
    if (window.confirm(`Send this email to ${draft.to_email}? You cannot take it back.`)) await act(`/jobs/${job.id}/send`, "POST");
  }

  return (
    <div className="max-w-[70ch] space-y-3">
      {draft.todo.length > 0 && (
        <div className="border-l-2 border-accent pl-3 text-sm">
          <p>The post also asks for these. Add them before you approve:</p>
          <ul className="list-disc pl-5 text-ink-2">
            {draft.todo.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      )}
      <label className="block text-sm">
        To
        <input
          className="field mt-1"
          type="email"
          value={to}
          disabled={!editable}
          placeholder="No email in the job post. Add one, or apply on their site"
          onChange={(e) => setTo(e.target.value)}
        />
      </label>
      <label className="block text-sm">
        Subject
        <input className="field mt-1" value={subject} maxLength={200} disabled={!editable} onChange={(e) => setSubject(e.target.value)} />
      </label>
      <label className="block text-sm">
        Message
        <textarea className="field mt-1 leading-relaxed" rows={14} value={body} disabled={!editable} onChange={(e) => setBody(e.target.value)} />
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={resume} disabled={!editable} onChange={(e) => setResume(e.target.checked)} />
        Attach my resume
      </label>
      {editable && (
        <div className="flex flex-wrap items-center gap-2">
          {(!approved || changed) && (
            <button className="btn btn-primary" disabled={busy || !to || !subject || !body} onClick={() => save(true)}>
              Approve
            </button>
          )}
          {changed && (
            <button className="btn" disabled={busy || !subject || !body} onClick={() => save(false)}>
              Save without approving
            </button>
          )}
          {approved && !changed && (
            <button className="btn" disabled={busy} onClick={() => save(false)}>
              Undo approval
            </button>
          )}
          {approved && !changed && (
            <button className="btn btn-primary" disabled={busy || !stats || stats.dry_run} onClick={send}>
              Send
            </button>
          )}
          {!changed && (
            <button
              className="btn"
              disabled={busy}
              onClick={async () => setTested(await act(`/jobs/${job.id}/send?test=true`, "POST"))}
            >
              Send a test to me
            </button>
          )}
          {!approved && (
            <button className="btn" disabled={busy} onClick={() => act(path, "POST")}>
              {busy ? "Working" : "Write it again"}
            </button>
          )}
        </div>
      )}
      {tested && <p role="status" className="text-sm">Test sent. Check your Gmail inbox.</p>}
      {editable && stats?.dry_run && (
        <p className="text-xs text-ink-3">Dry run is on, so only test emails to you can be sent.</p>
      )}
    </div>
  );
}
