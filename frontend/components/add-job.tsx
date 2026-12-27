"use client";

import { Plus } from "lucide-react";
import { useRef, useState } from "react";
import { api } from "@/lib/api";

export function AddJob({ onAdded }: { onAdded: (id: number) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const form = useRef<HTMLFormElement>(null);
  const [message, setMessage] = useState<string>();
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage(undefined);
    try {
      const body = Object.fromEntries(new FormData(event.currentTarget));
      const { id } = await api<{ id: number; is_new: boolean }>("/jobs", "POST", body);
      form.current?.reset();
      dialog.current?.close();
      onAdded(id);
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button className="btn" onClick={() => dialog.current?.showModal()}>
        <Plus size={16} aria-hidden /> Add a job
      </button>
      <dialog
        ref={dialog}
        aria-labelledby="add-title"
        className="m-auto w-[min(36rem,calc(100vw-2rem))] rounded-lg border border-line-strong bg-surface p-5 text-ink"
      >
        <h2 id="add-title" className="text-lg font-semibold">
          Add a job
        </h2>
        <p className="mt-1 text-sm text-ink-2">
          Paste a link. For LinkedIn and other sites that need a login, paste the job text instead.
        </p>
        <form ref={form} onSubmit={submit} className="mt-4 space-y-3">
          <Field name="url" label="Job link" type="url" placeholder="https://" />
          <label className="block text-sm">
            <span className="mb-1 block text-ink-2">Job text</span>
            <textarea name="text" rows={6} className="field" />
          </label>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field name="title" label="Job title" />
            <Field name="company" label="Company" />
            <Field name="location" label="Location" placeholder="Remote - India" />
          </div>
          <p className="text-xs text-ink-3">Title and company are needed when you paste text.</p>
          {message && (
            <p role="alert" className="rounded-md border border-line-strong bg-bg p-3 text-sm">
              {message}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <button type="button" className="btn" onClick={() => dialog.current?.close()}>
              Cancel
            </button>
            <button className="btn btn-primary" disabled={busy}>
              {busy ? "Reading the job" : "Add job"}
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}

function Field({ label, ...input }: { label: string } & React.ComponentProps<"input">) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block text-ink-2">{label}</span>
      <input className="field" {...input} />
    </label>
  );
}
