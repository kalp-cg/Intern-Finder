import Link from "next/link";
import { stipend } from "@/lib/format";
import type { Job } from "@/lib/types";
import { Score } from "./ui";

export function JobRow({ job, href, selected = false }: { job: Job; href: string; selected?: boolean }) {
  return (
    <Link
      href={href}
      scroll={false}
      aria-current={selected ? "true" : undefined}
      className={`flex items-start gap-3 border-l-2 px-3 py-3 ${selected ? "border-l-accent bg-raised" : "border-l-transparent hover:bg-surface"}`}
    >
      <Score value={job.score} />
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium">{job.title}</span>
        <span className="block truncate text-xs text-ink-2">
          {job.company} · {job.location || "Location not listed"}
        </span>
        <span className="mt-0.5 block truncate text-xs text-ink-3">{job.filter_reason ?? stipend(job)}</span>
      </span>
    </Link>
  );
}
