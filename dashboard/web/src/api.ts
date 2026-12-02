import type {Segment, SourceClip} from "./cut";
export type {Segment, SourceClip} from "./cut";

export type Scope = { brand_id: string; project_id: string; account_id: string };
export type Session = {
  unlocked: boolean; csrf: string; owner_key_configured?: boolean;
  owner_enrolled?: boolean; owner_key_available?: boolean;
};
export type Workspace = {
  brands: { id: string; name: string; tagline: string; target_audience: string; pillars: string[]; voice: {tone: string[]} }[];
  projects: { id: string; brand_id: string; name: string }[];
  accounts: { id: string; brand_id: string; platform: string; handle: string; revision: number }[];
  workflows: { id: string; title: string }[];
  active_brand_id?: string;
  active_project_id?: string;
};
export type Item = {
  id: string; title: string; revision: number; status: string; format: string; platform: string;
  content_revision: number; current_approval?: boolean; hook: string; body: string; caption: string; cta: string;
  asset_paths?: string[];
};
export type Event = {
  id: string; title: string; revision: number; status: string; effective_status: string; scheduled_at: string;
};
export type Task = {
  id: string; title: string; revision: number; status: string; description: string; workflow?: string;
  expected_deliverables: string[];
};
export type Memory = { id: string; summary: string; scope: string; kind: string; confirmation?: {evidence: string}; retrieval: {reason: string} };
export type Publication = { id: string; content_id: string; owner_report: string; url?: string; post_id?: string; published_at?: string };
export type Metric = { id: string; publication_report_id: string; source: string; metrics: Record<string, number>; window_start: string; window_end: string };
export type Evidence = { source: string; claim: string };
export type Finding = { id: string; revision: number; project_id?: string | null; topic: string; summary: string; status: string; evidence?: Evidence[]; review_note?: string };
export type Idea = { id: string; revision: number; project_id?: string | null; title: string; angle: string; status: string; research_ids?: string[]; selection_note?: string };

export type ViewData = {
  counts?: Record<string, number>; content?: Item[]; calendar?: Event[]; tasks?: Task[]; memories?: Memory[];
  reports?: Publication[]; metrics?: Metric[]; research?: Finding[]; ideas?: Idea[];
};
export type Challenge = {
  challenge: string; confirmation: string; action: "approve" | "revoke"; content_id: string;
  content_revision: number; revision: number; sha256: string; expires_in: number;
  assets: {path: string; sha256: string}[];
  deliverables: Record<string, string | string[] | null>;
};
export type Mutate = (path: string, values: Record<string, unknown>) => Promise<void>;

export class ApiError extends Error {
  constructor(message: string, readonly status: number) { super(message); }
}

export function scopeValues(scope: Scope) {
  return Object.fromEntries(Object.entries(scope).filter(([, value]) => Boolean(value)));
}

export async function request<T>(
  path: string, options: {signal?: AbortSignal; csrf?: string; body?: Record<string, unknown>} = {},
): Promise<T> {
  const response = await fetch(`/api/${path}`, {
    credentials: "same-origin",
    signal: options.signal,
    ...(options.body === undefined ? {} : {
      method: "POST",
      headers: {"Content-Type": "application/json", "X-CSRF-Token": options.csrf || ""},
      body: JSON.stringify(options.body),
    }),
  });
  const payload = await response.json().catch(() => ({}));
  options.signal?.throwIfAborted();
  if (!response.ok) throw new ApiError(payload.detail || "The local server could not complete the request.", response.status);
  return payload;
}

export type BrainName = "local" | "claude" | "antigravity";
export type BrainStatus = { available: boolean; detail: string };
export type Recipe = {
  width: number; height: number; fps: number; target_seconds: {min: number; max: number};
  hook_seconds: number; avg_shot_seconds: number;
  layout: {kind: "full"} | {kind: "split"; generated_region: "top" | "bottom"; generated_ratio: number};
  captions: {
    enabled: boolean; font: string; size: number; color: string; outline_color: string; outline: number;
    position: "auto" | "top" | "center" | "bottom"; max_words: number; highlight_color: string | null; uppercase: boolean;
  };
  zoom: {punch_in: number; every_n_segments: number};
  music: {volume: number; duck_under_speech: boolean};
};
export type ReelType = { id: string; name: string; revision: number; recipe: Recipe; reference_paths?: string[] };
export type ReelJob = {
  id: string; revision: number; status: string; brain?: string; content_id: string; reel_type_id: string;
  error?: string | null; video_url?: string | null; created_at: string; revisions?: string[];
  effects?: Effect[]; effects_applied?: Effect[] | null; effects_error?: string | null; step?: "effects" | "cut" | null;
  plan_path?: string | null; edit_error?: string | null;
};
export type ReelSource = {clips: SourceClip[]; segments: Segment[]; ai_segments: Segment[]; limit: number};
export type Effect = { fx: string; start: number; end: number; text?: string; options: Record<string, string> };
export type EffectItem = { name: string; description: string; options: string[] };
export type EffectCatalog = { available: true; items: EffectItem[] } | { available: false; detail: string };
export type ReelTask = {
  id: string; status: "running" | "done" | "failed"; name?: string; error?: string | null;
  kind?: string; job_id?: string; images?: string[];
};
export type ReelsData = {
  types: ReelType[]; jobs: ReelJob[]; scripts: {id: string; title: string; status: string}[];
  media: {raw: string[]; style: string[]; music: string[]; library: string[]};
  brains: Record<BrainName, BrainStatus>; default_brain: string; tasks: ReelTask[]; effects: EffectCatalog;
};
