export const STATUS_LABELS = {
  found: "Found",
  filtered: "Filtered out",
  skipped: "Skipped",
  drafted: "Drafted",
  approved: "Approved",
  sent: "Sent",
  replied: "Replied",
  interview: "Interview",
  rejected: "Rejected",
} as const;

export type Status = keyof typeof STATUS_LABELS;

export const PIPELINE: Status[] = ["found", "drafted", "approved", "sent", "replied", "interview", "rejected"];

/** Statuses you may set by hand. Drafted and approved only come from the email steps. */
export const MANUAL: Status[] = ["found", "sent", "replied", "interview", "rejected", "skipped"];

export const ROLE_LABELS: Record<string, string> = {
  fullstack: "Full-stack",
  ai: "AI",
  backend: "Backend",
  software: "Software (general)",
};

export type Job = {
  id: number;
  title: string;
  company: string;
  location: string;
  role_type: string | null;
  stipend_text: string | null;
  stipend_inr: number | null;
  status: Status;
  filter_reason: string | null;
  flags: string[];
  source: string;
  applied_via: string | null;
  score: number | null;
  posted_at: string | null;
  created_at: string;
};

export type JobDetail = Job & {
  url: string | null;
  description: string;
  reasons: string[];
  missing_skills: string[];
  score_model: string | null;
  draft: { to_email: string | null; subject: string; body: string; todo: string[]; attach_resume: boolean; sent_at: string | null } | null;
  events: { id: number; text: string; created_at: string }[];
};

export type Stats = {
  counts: Record<Status, number>;
  unscored: number;
  searching: boolean;
  dry_run: boolean;
  llm_ready: boolean;
  email: string;
  autopilot: { on: boolean; paused: boolean; waiting: number; sent_today: number };
  search: {
    started_at: string;
    finished_at: string | null;
    companies: number;
    checked: number;
    matched: number;
    filtered: number;
    scored: number;
    errors: string[];
    score_problem?: string | null;
  } | null;
};

export type Company = {
  id: number;
  name: string;
  source: string;
  board: string;
  yc: boolean;
  last_checked_at: string | null;
  last_error: string | null;
};
