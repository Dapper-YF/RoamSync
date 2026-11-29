import { apiFetch } from "../auth/runtime";
import { ApiRequestError } from './apiTripPlanningRepository';

export const expenseCategories = { food: '餐饮', transport: '交通', ticket: '门票', lodging: '住宿', shopping: '购物', other: '其他' };
export type ExpenseCategory = keyof typeof expenseCategories;
export interface ExpenseInput {
  idempotency_key: string; amount_fen: number; category: ExpenseCategory; description: string; spent_at: string;
}
export interface Expense extends ExpenseInput {
  id: string; trip_id: string; created_at: string; duplicate: boolean; voided_at: string | null; void_reason: string | null;
}
export type PendingExpense = { kind: 'create'; input: ExpenseInput } | { kind: 'void'; id: string; reason: string };
export function amountInFen(text: string): number | null {
  if (!/^\d+(\.\d{1,2})?$/.test(text.trim())) return null;
  const [yuan, fraction = ''] = text.trim().split('.');
  const fen = Number(yuan) * 100 + Number(fraction.padEnd(2, '0'));
  return Number.isSafeInteger(fen) && fen > 0 ? fen : null;
}
async function request<T>(tripId: string, path: string, method?: string, body?: unknown): Promise<T> {
  const response = await apiFetch(`/api/v1/trips/${encodeURIComponent(tripId)}/expenses${path}`, {
    cache: 'no-store', method, ...(body ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new ApiRequestError(response.status, typeof data.detail === 'string' ? data.detail : data.detail?.message || `费用操作失败（${response.status}）`);
  }
  return response.json();
}
export const expenseRepository = {
  list: (tripId: string, offset = 0) => request<Expense[]>(tripId, `?limit=20&offset=${offset}`),
  submit: (tripId: string, pending: PendingExpense) => pending.kind === 'create'
    ? request<Expense>(tripId, '', 'POST', pending.input)
    : request<Expense>(tripId, `/${encodeURIComponent(pending.id)}/void`, 'PUT', { reason: pending.reason }),
};
