import { apiFetch } from "../auth/runtime";

export type PostKind = "journal" | "place" | "route";
export const kindLabel: Record<PostKind, string> = { journal: "游记", place: "地点", route: "路线" };

export interface Cover {
  filename: string;
  title: string;
  author: string;
  url: string;
  license: string;
  license_url: string;
  changes: string;
}

export interface Stop {
  name: string;
  category: "sight" | "food" | "culture" | "nature" | "shopping";
  longitude: number;
  latitude: number;
  offset_minutes: number;
  duration_minutes: number;
  cost_fen: number | null;
}

export interface Post {
  id: string;
  kind: PostKind;
  title: string;
  body: string;
  author: string;
  city: string;
  cover: Cover | null;
  stops: Stop[];
  duration_minutes: number | null;
  sample: boolean;
  bookmarked: boolean;
  can_withdraw: boolean;
  status?: PostStatus;
  version?: number;
  revision?: number;
  media_ids?: string[];
  avatar?: CommunityAvatar;
}

export type PostStatus = "published" | "hidden" | "withdrawn";
export type CommunityAvatar = 0 | 1 | 2;
export type StaffRole = "community_moderator" | "system_admin";
export type Page<T> = { items: T[]; next_offset: number | null };

export const postStatusLabel: Record<PostStatus, string> = { published: "已发布", hidden: "已下架", withdrawn: "已撤回" };
export const reportCategories = {
  privacy: "泄露隐私", safety: "人身安全", spam: "垃圾信息", copyright: "侵权", other: "其他",
} as const;
export type ReportCategory = keyof typeof reportCategories;
export const decisionLabels: Record<string, string> = {
  open: "待处理", pending: "待处理", resolved: "已处理", dismissed: "已结案",
  dismiss: "未采取措施", hide: "已下架", restore: "已恢复", uphold: "维持原决定", reverse: "采纳申诉",
  post_hidden: "下架帖子", post_restored: "恢复帖子", user_restricted: "限制发帖", user_unrestricted: "解除发帖限制",
  appeal_resolved: "申诉已处理", case_resolved: "案件已处理", release_settings_changed: "社区设置已调整",
};

export interface Feed {
  items: Post[];
  cities: string[];
  next_offset: number | null;
}

export interface ImportPreview {
  version: number;
  date: string;
  stops: (Stop & { index: number; start_minute: number })[];
  conflicts: string[];
  added_fen: number;
  planned_fen: number;
  daily_budget_fen: number | null;
  unknown_costs: number;
}

export class CommunityError extends Error {
  constructor(readonly status: number, message: string, readonly code?: string) { super(message); }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  return communityRequest<T>(`/api/v1/community${path}`, init);
}

export async function adminRequest<T>(path: string, init?: RequestInit): Promise<T> {
  return communityRequest<T>(`/api/v1/admin/community${path}`, init);
}

export async function communityRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(path, init);
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const detail = typeof data.detail === "string" ? data.detail : data.detail?.message;
    throw new CommunityError(response.status, detail || "暂时无法完成，请重试。", data.detail?.code);
  }
  return response.status === 204 ? undefined as T : response.json();
}

export function postJson<T>(path: string, body: object) {
  return request<T>(path, jsonBody("POST", body));
}

export function jsonBody(method: "POST" | "PUT" | "PATCH", body: object): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

export function readError(error: unknown) {
  return error instanceof Error ? error.message : "暂时无法完成，请重试。";
}

export function formatTime(minutes: number) {
  return [Math.floor(minutes / 60), minutes % 60].map(value => String(value).padStart(2, "0")).join(":");
}

export function formatCost(fen: number) {
  return new Intl.NumberFormat("zh-CN", { style: "currency", currency: "CNY", maximumFractionDigits: 2, minimumFractionDigits: 0 }).format(fen / 100);
}

export const cityName = (city: string) => city.trim().replace(/市$/, "");
