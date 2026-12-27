import type { Job } from "./types";

export function ago(iso: string): string {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 60 * 24) return `${Math.round(minutes / 60)} h ago`;
  const days = Math.round(minutes / 60 / 24);
  return days === 1 ? "1 day ago" : `${days} days ago`;
}

export function dateTime(iso: string): string {
  return new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}

export function stipend(job: Job): string {
  if (job.stipend_inr) return `From ₹${job.stipend_inr.toLocaleString("en-IN")} a month`;
  return job.stipend_text ?? "Stipend unknown";
}
