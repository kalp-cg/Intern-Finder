import { STATUS_LABELS, type Status } from "@/lib/types";

export function Score({ value, large = false }: { value: number | null; large?: boolean }) {
  return (
    <span
      className={`num shrink-0 ${large ? "text-4xl font-medium" : "w-8 text-right text-sm"} ${value === null ? "text-ink-3" : ""}`}
      aria-label={value === null ? "Not scored yet" : `Score ${value} out of 100`}
    >
      {value ?? "–"}
    </span>
  );
}

export function StatusTag({ status }: { status: Status }) {
  return <span className="rounded border border-line-strong px-1.5 py-0.5 text-xs text-ink-2">{STATUS_LABELS[status]}</span>;
}

export function ErrorNote({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div role="alert" className="flex items-center justify-between gap-3 rounded-md border border-line-strong bg-surface p-3 text-sm">
      <span>{message}</span>
      {retry && (
        <button className="btn" onClick={retry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function Loading({ rows = 5 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Loading" className="space-y-2">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="h-12 animate-pulse rounded-md bg-surface" />
      ))}
    </div>
  );
}
