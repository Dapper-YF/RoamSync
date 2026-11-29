import { apiFetch } from "../auth/runtime";
import { createRequestId } from "../utils/createRequestId";
import type { AssistantSession, CandidatePresentation } from "../domain/types";
import type {RevisionReviewData} from './RevisionReview';

export type Choice = { time_period?: string|null; id: string; kind: "selected" | "optional" | "free_window" | "cancelled"; label: string; source_ref: string; decision_ref: string; place_id: string | null; day_date: string | null; start: string | null; end: string | null; activity_id: string | null;
  intent_metadata?: {preferred_start?: string|null; preferred_end?: string|null; duration_minutes?: number|null; duration_source?:string; source_quote?: string; note?:string} };
export type Activity = { id: string; place_id: string; name: string; display_name: string; scheduled_time: string; duration_minutes: number; schedule_locked: boolean; version: number; note: string | null };
export type Arrangement = { version: number; trip: { id: string; title: string; destination: string; start_date: string; end_date: string; version: number }; days: { id: string; date: string; activities: Activity[]; route_legs: { duration_minutes: number; is_estimated: boolean }[] }[]; items: Choice[] };
export type Run = { id: string; status: string; base_trip_version?: number; error_code?: string | null; error_message: string | null; response_text: string | null; pending_interrupt?: { kind: string; revision_id?: string; questions?: string[] } | null };
export type Revision = { presentation_hash?: string; review?: RevisionReviewData; planning_goals?: { hard_goals?: { max_walking_minutes?: number | null } }; goal_satisfaction?: { results: { evidence: Record<string, unknown> }[] }; id: string; status: string; reason: string; proposed_snapshot: { activities: { candidate_id: string; replaces_activity_id: string | null; place_candidate_id: string; day_date: string; planned_start_time: string; duration_minutes: number; reason?: string }[]; route_legs?: { duration_minutes: number; provider: string; is_estimated: boolean }[] }; validation_result: { warnings?: { message: string }[] } };
export type PlaceResult = { name: string; provider_place_id: string; address?: string; neighborhood?: string; description?: string; [key: string]: unknown };
export const clock = (v?: string | null) => v?.slice(0, 5) ?? "";
export const choiceLabels: Record<string, string> = { selected: "已选 · 时间未定", optional: "备选 · 可以不去", free_window: "保留空闲", blank_day: "整天留白", cancelled: "已撤销", appointment: "你提供的固定预约" };

export class AssistantRequestError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

export async function assistantRequest<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(`/api/v1${url}`, { ...init, headers: { "Content-Type": "application/json", ...init?.headers } });
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    const message = response.status === 409 ? "这份安排刚刚有了新修改。本次操作没有覆盖它，请刷新并核对后再试。"
      : detail?.code === "origin_denied" ? "当前页面地址未获服务器许可（HTTP 403）。请从部署的 RoamSync 入口打开。"
      : typeof detail === "string" ? detail
      : detail?.message ?? `暂时无法完成操作（HTTP ${response.status}），请稍后重试。`;
    throw new AssistantRequestError(response.status, message);
  }
  return response.status === 204 ? undefined as T : response.json();
}

// This is a permission declaration, not an intent classifier. The server still
// grounds the current utterance and validates all mutations and version fences.
export function arrangementAction(message: string, arrangement: Arrangement, messageId: string, revision?: Revision) {
  const simple = /改成备选|改为备选|设为备选|作为备选|^(?:请)?保留|^(?:今天)?(?:不想去|不去|取消)/.test(message)
    || /^[^，。；]+(?:还是|仍是|仍为)备选(?:[，,](?:不要|别)(?:把它)?排进去)?[。！! ]*$/.test(message);
  const reschedule = /改期|(?:日期|出发|返程).{0,8}(?:改到|改为|调整到)|(?:改到|改为)(?:明天|后天|下周|\d{4}[-年]|\d{1,2}月)/.test(message);
  return { trip_id: arrangement.trip.id, expected_version: arrangement.version, operation: reschedule ? "reschedule_trip" : simple ? "edit_arrangement" : "plan_trip", authorization_message_id: messageId,
    ...(revision?.status==='pending' && revision.presentation_hash && revision.review?.complete ? { revision_id: revision.id, revision_hash:revision.presentation_hash } : {}) };
}

export async function adoptReviewedRevision<T=AssistantSession>(sessionId:string,arrangement:Arrangement,revision:Revision,context:Record<string,unknown>={}) : Promise<T> {
  if (!revision.presentation_hash || !revision.review?.complete || revision.review.base_trip_version!==arrangement.version)
    throw new Error('请重新查看当前版本的完整修改候选后再采用。');
  const id=createRequestId(),message='请采用并保存当前这份修改候选。';
  return assistantRequest<T>(`/assistant/sessions/${encodeURIComponent(sessionId)}/messages`,{method:'POST',body:JSON.stringify({message,message_id:id,
    context:{...context,version:'assistant-context-v1',surface:'trip',read_trip_id:arrangement.trip.id,
      action_target:arrangementAction(message,arrangement,id,revision)}})});
}

export type ReceiveSession = (session: AssistantSession) => void;

export class CandidateDecisionError extends Error {
  constructor(message: string, readonly status: number, readonly code?: string) { super(message); }
}
export async function decideConversationCandidate(sessionId: string, candidate: CandidatePresentation, requestId: string, accept = true): Promise<AssistantSession> {
  const response = await apiFetch(`/api/v1/assistant/sessions/${encodeURIComponent(sessionId)}/candidate-decision`, {
    method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify({protocol_version:2, request_id:requestId, prepared_id:candidate.prepared_id, prepared_hash:candidate.prepared_hash, presentation_hash:candidate.presentation_hash, accept}),
  });
  if (!response.ok) {
    const body = await response.json().catch(()=>({}));
    const detail=body.detail;
    throw new CandidateDecisionError(typeof detail==='string'?detail:detail?.message??'保存未完成，请重新读取会话后重试。',response.status,detail?.code);
  }
  return response.json();
}
