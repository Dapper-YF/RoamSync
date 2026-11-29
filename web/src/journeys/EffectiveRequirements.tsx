import { apiFetch } from "../auth/runtime";
import { useEffect, useState } from "react";
import "./EffectiveRequirements.css";

type Requirement = {
  id: string;
  key?: string;
  value?: unknown;
  strength?: "hard" | "soft";
  text: string;
  status: "active" | "revoked" | "superseded";
  scope: { kind: string; day_index?: number | null; date?: string | null };
};
export type RequirementsState = {
  version: number;
  records: Requirement[];
  effective_by_day?: Record<string, Requirement[]>;
  effective_by_date?: Record<string, Requirement[]>;
};
type Kind = "draft" | "trip";
type Props = { kind: Kind; id: string; disabled?: boolean; onChanged?: () => void };

const requirementPath = (kind: Kind, id: string) =>
  `/api/v1/${kind === "draft" ? "drafts" : "trips"}/${encodeURIComponent(id)}/requirements`;

function isRequirement(value: unknown): value is Requirement {
  if (!value || typeof value !== "object") return false;
  const record = value as Partial<Requirement>;
  return typeof record.id === "string" && typeof record.text === "string" &&
    !!record.scope && typeof record.scope.kind === "string" &&
    (record.status === "active" || record.status === "revoked" || record.status === "superseded");
}

function checkedState(value: unknown): RequirementsState {
  if (!value || typeof value !== "object") throw new Error("旅行偏好暂时无法读取。");
  const state = value as Partial<RequirementsState>;
  const validScopes = [state.effective_by_day, state.effective_by_date].every(scopes =>
    scopes === undefined || (scopes !== null && typeof scopes === "object" && !Array.isArray(scopes) &&
      Object.values(scopes).every(rows => Array.isArray(rows) && rows.every(isRequirement))));
  if (!Number.isInteger(state.version) || !Array.isArray(state.records) || !state.records.every(isRequirement) || !validScopes) {
    throw new Error("旅行偏好暂时无法读取。");
  }
  return state as RequirementsState;
}

export function useRequirements(kind: Kind, id: string, version?: number) {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<{ request: string; state?: RequirementsState; error?: string }>();
  const path = requirementPath(kind, id);
  const request = `${path}:${version}:${attempt}`;

  useEffect(() => {
    const controller = new AbortController();
    apiFetch(path, { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error();
      const state = checkedState(await response.json());
      if (!controller.signal.aborted) setResult({ request, state });
    }).catch(() => {
      if (!controller.signal.aborted) setResult({ request, error: "暂时读不到旅行偏好。" });
    });
    return () => controller.abort();
  }, [path, request]);

  const current = result?.request === request ? result : undefined;
  return { state: current?.state, error: current?.error, reload: () => setAttempt(n => n + 1) };
}

export function EffectiveRequirements({ version, ...props }: Props & { version?: number }) {
  const requirements = useRequirements(props.kind, props.id, version);
  return <RequirementList {...props} {...requirements} showHeading />;
}

function dateLabel(value: string, kind: Kind) {
  if (kind === "draft") return `第 ${value} 天`;
  const [, month, day] = value.split("-");
  return `${Number(month)} 月 ${Number(day)} 日`;
}

export function RequirementList({ kind, id, state, error, reload, disabled, onChanged, showHeading }: Props & ReturnType<typeof useRequirements> & { showHeading?: boolean }) {
  const [editing, setEditing] = useState<string>();
  const [scope, setScope] = useState("");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{ text: string; failed?: boolean }>();
  const byDay = state?.effective_by_day ?? state?.effective_by_date ?? {};
  const seen = new Set<string>();
  const active = [...(state?.records ?? [])].reverse().filter(record => {
    if (record.status !== "active") return false;
    if (record.key !== "user_requirement") return true;
    const identity = JSON.stringify([record.text, record.value ?? null, record.strength ?? "soft",
      Object.entries(record.scope).sort(([left], [right]) => left.localeCompare(right))]);
    if (seen.has(identity)) return false;
    seen.add(identity);
    return true;
  }).reverse();
  const history = state?.records.filter(record => record.status !== "active") ?? [];

  async function revoke(record: Requirement) {
    if (!state || busy) return;
    setBusy(true);
    setFeedback(undefined);
    try {
      const response = await apiFetch(`${requirementPath(kind, id)}/revoke`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          expected_version: state.version,
          requirement_id: record.id,
          ...(scope ? kind === "draft" ? { day_index: Number(scope) } : { day_date: scope } : {}),
        }),
      });
      if (!response.ok) throw new Error();
      setEditing(undefined);
      setFeedback({ text: scope ? `已取消 ${dateLabel(scope, kind)}的这条偏好。` : "已取消这条偏好。" });
      reload();
      onChanged?.();
    } catch {
      setFeedback({ text: "暂时无法取消，请重新读取后再试。", failed: true });
      reload();
    } finally {
      setBusy(false);
    }
  }

  return <section className="journey-preferences" aria-label="这趟旅行的偏好">
    {showHeading && <h2>旅行偏好</h2>}
    {error && <p role="alert">{error} <button onClick={reload}>重试</button></p>}
    {feedback && <p role={feedback.failed ? "alert" : "status"}>{feedback.text}</p>}
    {!state && !error && <p role="status">正在读取偏好…</p>}
    {state && !active.length && <p>目前没有生效的旅行偏好。</p>}
    {!!active.length && <ul className="journey-preference-list">{active.map(record => {
      const dates = Object.keys(byDay).filter(day => byDay[day].some(item => item.id === record.id));
      const dateText = dates.length === Object.keys(byDay).length && dates.length > 0
        ? "整趟旅行"
        : dates.map(day => dateLabel(day, kind)).join("、") || (record.scope.date && dateLabel(record.scope.date, kind));
      return <li key={record.id}>
        <div className="journey-preference-row">
          <div><strong>{record.text}</strong>{dateText && <p>{dateText}</p>}</div>
          {editing !== record.id && !disabled && <button disabled={busy} aria-label={`编辑偏好：${record.text}`} onClick={() => {
            setScope(""); setEditing(record.id); setFeedback(undefined);
          }}>编辑</button>}
        </div>
        {editing === record.id && !disabled && <div className="journey-preference-edit">
          {dates.length > 1 && <label>想取消哪几天？
            <select value={scope} disabled={busy} onChange={event => setScope(event.target.value)}>
              <option value="">这条偏好的所有日期</option>
              {dates.map(day => <option key={day} value={day}>仅 {dateLabel(day, kind)}</option>)}
            </select>
          </label>}
          <div className="journeys-actions">
            <button disabled={busy} onClick={() => void revoke(record)}>取消这条偏好</button>
            <button disabled={busy} onClick={() => setEditing(undefined)}>返回</button>
          </div>
        </div>}
      </li>;
    })}</ul>}
    {!!history.length && <details className="journey-preference-history">
      <summary>过去的偏好</summary>
      <ul>{history.map(record => <li key={record.id}>{record.text} · {record.status === "revoked" ? "已取消" : "已被新偏好替换"}</li>)}</ul>
    </details>}
  </section>;
}
