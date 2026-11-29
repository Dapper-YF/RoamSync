import { apiFetch } from "./runtime";
import type { StaffRole } from "../community/communityApi";

export type AccountKind = "email" | "phone";
export type Identity = { kind: AccountKind; identifier: string };
export type AuthUser = Identity & { id: string; verified: boolean; test_account: boolean };
export type AuthState = {
  user: AuthUser | null;
  csrf_token?: string;
  expired?: boolean;
  registration_enabled: boolean;
  recovery_enabled: boolean;
  clear_data_enabled?: boolean;
  verification_mode?: "test" | "email";
  staff_roles?: StaffRole[];
  staff_verified?: boolean;
};

export class AuthError extends Error {
  constructor(message: string, readonly status: number, readonly field?: string, readonly code?: string) { super(message); }
}

export async function accountRequest<T>(path: string, body?: object, signal?: AbortSignal): Promise<T> {
  const response = await apiFetch(`/api/v1/auth/${path}`, body === undefined ? { signal } : {
    signal, method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    const detail = error?.detail;
    throw new AuthError(
      typeof detail?.message === "string" ? detail.message : response.status === 429
        ? "请求太频繁，请稍后再试。" : "操作暂时无法完成，请稍后重试。",
      response.status, typeof detail?.field === "string" ? detail.field : undefined,
      typeof detail?.code === "string" ? detail.code : undefined,
    );
  }
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  return text ? JSON.parse(text) as T : undefined as T;
}
