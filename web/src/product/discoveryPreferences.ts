import { apiFetch, requestScope } from "../auth/runtime";
import { useEffect, useState } from "react";
import type { DiscoveryFilters } from "../domain/explore";
import { useAccount } from "../auth/AccountProvider";

export const preferencesSavedEvent = "roamsync:travel-preferences-saved";
export interface SavedDiscoveryFilters { radius_meters: number; min_rating: number | null; max_food_price_yuan: number | null; include_unknown: boolean; use_preferences: boolean }
export interface TravelPreferences { version: "travel-preferences-v1"; preferred_categories: string[]; interests: string[]; discovery_filters?: SavedDiscoveryFilters }
export const defaultDiscoveryFilters: SavedDiscoveryFilters = { radius_meters: 3000, min_rating: null, max_food_price_yuan: null, include_unknown: true, use_preferences: true };
export function preferenceSignature(value: TravelPreferences) {
  return JSON.stringify([value.preferred_categories, value.interests, { ...defaultDiscoveryFilters, ...value.discovery_filters }]);
}
const endpoint = "/api/v1/me/travel-preferences";
export async function readPreferences(signal?: AbortSignal): Promise<TravelPreferences> {
  const response = await apiFetch(endpoint, { signal });
  if (!response.ok) throw Error("偏好暂时无法读取，请重试。");
  const value = await response.json();
  return { ...value, preferred_categories: value.preferred_categories ?? [], interests: value.interests ?? [] };
}
export async function writePreferences(value: TravelPreferences) {
  const response = await apiFetch(endpoint, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(value) });
  if (!response.ok) throw Error("偏好保存失败，请检查输入后重试。");
  const saved = await response.json() as TravelPreferences;
  window.dispatchEvent(new CustomEvent(preferencesSavedEvent, { detail: { preferences: saved, source: "explicit-user-selection" } }));
  return saved;
}
// Serialize field changes and reload the server record so filters never erase interests.
let pending: Promise<unknown> = Promise.resolve();
export function saveDiscoveryFilters(patch: Partial<SavedDiscoveryFilters>) {
  const owner = requestScope();
  const task = pending.catch(() => {}).then(async () => {
    if (owner !== requestScope()) return;
    const current = await readPreferences();
    if (owner !== requestScope()) return;
    return writePreferences({ ...current, discovery_filters: { ...defaultDiscoveryFilters, ...current.discovery_filters, ...patch } });
  });
  pending = task;
  return task;
}
export function asDiscoveryFilters(value: SavedDiscoveryFilters): DiscoveryFilters {
  return { radius: value.radius_meters, min_rating: value.min_rating ?? undefined, max_food_price_yuan: value.max_food_price_yuan ?? undefined, include_unknown: value.include_unknown, use_preferences: value.use_preferences };
}
export function useDiscoveryFilters() {
  const account = useAccount();
  const guest = !!account && !account.state?.user;
  const [filters, setFilters] = useState(() => guest ? { ...defaultDiscoveryFilters, use_preferences: false } : defaultDiscoveryFilters);
  const [ready, setReady] = useState(guest);
  const [signature, setSignature] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    if (guest) return;
    const controller = new AbortController();
    let receivedSave = false;
    readPreferences(controller.signal).then(value => { if (!controller.signal.aborted && !receivedSave) { setFilters({ ...defaultDiscoveryFilters, ...value.discovery_filters }); setSignature(preferenceSignature(value)); } }).catch(e => { if (!controller.signal.aborted && !receivedSave) setError(e.message); }).finally(() => { if (!controller.signal.aborted) setReady(true); });
    const saved = (event: Event) => { receivedSave = true; const value = (event as CustomEvent<{preferences: TravelPreferences}>).detail.preferences; setFilters({ ...defaultDiscoveryFilters, ...value.discovery_filters }); setSignature(preferenceSignature(value)); setReady(true); setError(""); };
    window.addEventListener(preferencesSavedEvent, saved);
    return () => { controller.abort(); window.removeEventListener(preferencesSavedEvent, saved); };
  }, [guest]);
  function change(patch: Partial<SavedDiscoveryFilters>) {
    setFilters(current => ({ ...current, ...patch, ...(guest ? { use_preferences: false } : {}) }));
    if (guest) {
      if (patch.use_preferences) account?.requireLogin("登录后可使用旅行偏好筛选地点。");
    } else void saveDiscoveryFilters(patch).catch(e => setError(e.message));
  }
  return { filters, change, error, ready, signature };
}
