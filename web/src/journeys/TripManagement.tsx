import { useEffect, useState, type FormEvent } from 'react';
import { ApiRequestError, ApiTripPlanningRepository } from '../data/apiTripPlanningRepository';
import type { ActualBudget, DayPlan, PlanningBudget, Trip, TripUpdateInput } from '../domain/types';
import { errorMessage, localDate, tripPhase } from './journeyApi';
import './TripManagement.css';
import { TripExpenses } from './TripExpenses';
import type { RequirementsState } from './EffectiveRequirements';

const repository = new ApiTripPlanningRepository();
const money = (fen: number | null) => fen == null ? '未设置' : `¥${(fen / 100).toLocaleString('zh-CN', { maximumFractionDigits: 2 })}`;
type Props = { trip: Trip; days: DayPlan[]; busy: boolean; refresh: () => Promise<void> };

export function dateChangeImpact(days: DayPlan[], start: string, end: string) {
  return days.map(day => ({ day, removed: day.date < start || day.date > end }));
}

const budgetLabels: Record<string, string> = {
  lodging: '住宿', transport: '交通', tickets: '门票', food: '餐饮',
  breakfast: '早餐', lunch: '午餐', dinner: '晚餐',
};

export function TripBudget({ trip, days, requirements }: Pick<Props, 'trip' | 'days'> & { requirements?: RequirementsState }) {
  const [budget, setBudget] = useState<{ actual: ActualBudget; planned: PlanningBudget }>();
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let current = true;
    setBudget(undefined); setError('');
    Promise.all([repository.getBudget(trip.id), repository.getPlanningBudget(trip.id)])
      .then(([actual, planned]) => { if (current) setBudget({ actual, planned }); })
      .catch(e => { if (current) setError(errorMessage(e)); });
    return () => { current = false; };
  }, [trip.id, trip.version, days, attempt]);
  const activities = days.flatMap(d => d.activities).filter(a => a.status !== 'skipped');
  const missing = activities.filter(a => a.estimatedCostFen === 0).length;
  const dates = Object.values(requirements?.effective_by_date ?? {});
  const activeAmounts = requirements?.records.filter(record =>
    record.status === 'active' && record.scope.kind === 'trip' &&
    typeof record.value === 'number' && Number.isSafeInteger(record.value) && record.value > 0 &&
    dates.length > 0 && dates.every(effective => effective.some(row => row.id === record.id))) ?? [];
  const components = activeAmounts.flatMap(record => {
    const label = record.key?.startsWith('budget_component:') && budgetLabels[record.key.slice('budget_component:'.length)];
    return label ? [{ id: record.id, label, amount: record.value as number }] : [];
  });
  const statedTotal = activeAmounts.find(record => record.key === 'budget_fen')?.value as number | undefined;
  return <section className="trip-budget" aria-label="预算与费用概览">
    <h2>这趟预算</h2>
    <dl className="trip-budget-totals">
      <div className="trip-budget-total"><dt>{trip.totalBudgetFen == null && statedTotal != null ? '你提到的总预算' : '总预算'}</dt><dd>{money(trip.totalBudgetFen ?? statedTotal ?? null)}</dd></div>
      {components.map(component => <div key={component.id}><dt>{component.label}预算</dt><dd>{money(component.amount)}</dd></div>)}
      <div><dt>已记账</dt><dd>{budget ? money(budget.actual.totalSpentFen) : error ? '暂不可用' : '读取中…'}</dd></div>
    </dl>
    {error && <p role="alert">费用暂时无法完整读取。 <button onClick={() => setAttempt(n => n + 1)}>重试费用</button></p>}
    <details className="trip-budget-estimates">
      <summary>查看估算与余额</summary>
      <dl className="trip-budget-totals">
        {trip.dailyBudgetFen != null && <div><dt>每日预算上限</dt><dd>{money(trip.dailyBudgetFen)}</dd></div>}
        <div><dt>活动费用估计</dt><dd>{budget ? (budget.planned.totalPlannedFen > 0 ? money(budget.planned.totalPlannedFen) : '尚无费用估计') : error ? '暂不可用' : '读取中…'}</dd></div>
        {budget?.actual.totalRemainingFen != null && <div><dt>预算余额（按已记账计算）</dt><dd>{money(budget.actual.totalRemainingFen)}</dd></div>}
      </dl>
      <p className="trip-management-muted">预计费用只包括已有估算的活动。住宿、餐饮、交通等费用以实际支出为准。</p>
      {missing > 0 && <p className="trip-budget-missing">{missing} 个活动费用为 0 或待核实。</p>}
      {budget && budget.planned.days.length > 0 && <ul className="trip-budget-days">{budget.planned.days.map(d => <li key={d.dayPlanId}><span>{d.date}</span><strong>{d.plannedFen > 0 ? money(d.plannedFen) : '未提供估计或记录为 0'}</strong></li>)}</ul>}
    </details>
    <TripExpenses key={trip.id} tripId={trip.id} onChanged={() => setAttempt(n => n + 1)} />
  </section>;
}

export function TripManagement({ trip, days, busy, refresh }: Props) {
  const [editing, setEditing] = useState(false);
  const [values, setValues] = useState({ title: trip.title, accommodation: trip.accommodation, start: trip.startDate, end: trip.endDate });
  const [baseVersion, setBaseVersion] = useState(trip.version);
  const [preview, setPreview] = useState(false);
  const [confirmedRemoval, setConfirmedRemoval] = useState(false);
  const [archiveReview, setArchiveReview] = useState(false);
  const [archiveVersion, setArchiveVersion] = useState(trip.version);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const archived = trip.status === 'archived' || !!trip.archivedAt;
  const changedDates = values.start !== trip.startDate || values.end !== trip.endDate;
  const impacts = dateChangeImpact(days, values.start, values.end);
  const removed = impacts.filter(i => i.removed);
  const addedDates: string[] = [];
  if (preview && changedDates) {
    for (let date = values.start; date <= values.end; date = new Date(Date.parse(date) + 86400000).toISOString().slice(0, 10)) {
      if (!days.some(day => day.date === date)) addedDates.push(date);
    }
  }
  const stale = editing && baseVersion !== trip.version;
  const disabled = busy || saving || trip.version == null;
  function begin() {
    setValues({ title: trip.title, accommodation: trip.accommodation, start: trip.startDate, end: trip.endDate });
    setBaseVersion(trip.version); setEditing(true); setPreview(false); setConfirmedRemoval(false); setError(''); setNotice('');
  }
  function review(event: FormEvent) {
    event.preventDefault(); setError('');
    if (!values.title.trim()) { setError('请输入旅行名称。'); return; }
    if (!values.start || !values.end || values.end < values.start) { setError('结束日期需要在出发日期当天或之后。'); return; }
    if (changedDates && Math.round((Date.parse(values.end) - Date.parse(values.start)) / 86400000) > 365) { setError('请将旅行日期设为一年以内。'); return; }
    setPreview(true); setConfirmedRemoval(false);
  }
  async function run(operation: () => Promise<unknown>, message: string) {
    setSaving(true); setError(''); setNotice('');
    try { await operation(); setEditing(false); setArchiveReview(false); await refresh(); setNotice(message); }
    catch (e) { setError(e instanceof ApiRequestError && e.status === 409 ? '旅行已在别处变化。你的输入已保留，请重新读取并核对后再保存。' : errorMessage(e)); }
    finally { setSaving(false); }
  }
  async function save() {
    if (baseVersion == null || stale || (removed.length > 0 && !confirmedRemoval)) return;
    const input: TripUpdateInput = { version: baseVersion, title: values.title.trim() };
    if (values.accommodation !== trip.accommodation) {
      input.accommodation = values.accommodation.trim(); input.accommodationPoiId = ''; input.accommodationAddress = ''; input.accommodationDistrict = ''; input.accommodationCoordinates = null;
    }
    if (changedDates) { input.startDate = values.start; input.endDate = values.end; input.confirmDayRemoval = removed.length > 0 && confirmedRemoval; }
    await run(() => repository.updateTrip(trip.id, input), '旅行信息已保存。');
  }
  return <section className="trip-management" aria-label="旅行信息管理"><div className="trip-management-heading"><div><h2>旅行信息</h2><p>{archived ? '已归档' : tripPhase(trip, localDate()) === 'history' ? '旅行日期已结束' : tripPhase(trip, localDate()) === 'active' ? '旅行日期进行中' : '旅行日期尚未开始'} · {days.reduce((n, d) => n + d.activities.length, 0) ? '已有日程' : trip.arrangementCount ? '有事项待排程' : '待生成日程'}</p></div><div className="trip-management-actions"><button disabled={disabled || archived} onClick={begin}>编辑旅行信息</button><button disabled={disabled || editing} onClick={() => { setArchiveVersion(trip.version); setArchiveReview(true); setError(''); }}>{archived ? '恢复归档旅行' : '归档旅行'}</button></div></div>
    <p>住宿：{trip.accommodation || '尚未记录'}{trip.accommodation && !trip.accommodationPoiId ? ' · 仅记录名称，位置待核实' : trip.accommodationAddress ? ` · ${trip.accommodationAddress}` : ''}</p>
    {trip.version == null && <p>版本信息尚未读取，重新读取后可以管理旅行。<button onClick={() => void refresh()}>重新读取旅行</button></p>}
    {editing && <form onSubmit={review} className="trip-management-form"><label>旅行名称<input required maxLength={120} value={values.title} onChange={e => { setValues(v => ({ ...v, title: e.target.value })); setPreview(false); }} /></label><label>住宿名称<input maxLength={240} placeholder="还没定可以留空" value={values.accommodation} onChange={e => { setValues(v => ({ ...v, accommodation: e.target.value })); setPreview(false); }} /></label><p className="trip-management-muted">修改住宿名称会清除旧住宿的位置绑定，日程保持原样；新住宿位置和交通需要重新核实。</p><div className="trip-management-dates"><label>出发日期<input type="date" required value={values.start} onChange={e => { setValues(v => ({ ...v, start: e.target.value })); setPreview(false); }} /></label><label>结束日期<input type="date" required min={values.start} value={values.end} onChange={e => { setValues(v => ({ ...v, end: e.target.value })); setPreview(false); }} /></label></div>
      {stale && <p role="alert">旅行已有新版本。输入仍保留，读取最新日程后，请重新打开编辑并核对。<button type="button" onClick={() => void refresh()}>重新读取最新日程</button></p>}
      <div className="trip-management-actions"><button disabled={disabled || stale}>核对修改影响</button><button type="button" disabled={saving} onClick={() => setEditing(false)}>取消编辑</button></div>
      {preview && <div className="trip-management-review" aria-label="旅行信息修改预览"><h3>保存前核对</h3><p>名称：{trip.title} → {values.title.trim()}</p><p>住宿：{trip.accommodation || '未记录'} → {values.accommodation.trim() || '未记录'}</p>{changedDates ? <><p>日期：{trip.startDate}—{trip.endDate} → {values.start}—{values.end}</p><p>按日历日期保留已有日程，不会把活动自动平移到新日期。新增日期为空白日，需继续筹划。</p><ul>{impacts.map(({ day, removed: removing }) => <li key={day.id}><strong>{day.date} · {removing ? '将移除这一天' : '保留原日程'}</strong><p>{day.activities.length ? day.activities.map(a => `${a.scheduledTime.slice(0, 5)} ${a.name}${a.scheduleLocked ? '（固定时间／预约）' : ''}`).join('；') : '暂无已排活动'}</p></li>)}{addedDates.map(date => <li key={date}><strong>{date} · 新增空白日</strong><p>尚无活动，需要继续筹划。</p></li>)}</ul><p>未排程事项与旅行要求仍由保存校验检查；如与新日期冲突，保存会被拒绝，请先处理冲突。正在执行或已经留下实际进度的日期和活动不能移除。</p>{removed.length > 0 && <label className="trip-management-confirm"><input type="checkbox" checked={confirmedRemoval} onChange={e => setConfirmedRemoval(e.target.checked)} />我已核对，将移除{removed.length}天及其中{removed.reduce((n, i) => n + i.day.activities.length, 0)}个已排活动（含固定时间／预约标记）；此操作无法在此恢复。</label>}</> : <p>日期和每天的活动保持原样。</p>}<button type="button" className="journeys-primary" disabled={disabled || stale || (removed.length > 0 && !confirmedRemoval)} onClick={() => void save()}>{saving ? '正在保存…' : changedDates ? '确认日期影响并保存' : '确认保存旅行信息'}</button></div>}
    </form>}
    {archiveReview && <div className="trip-management-review"><h3>{archived ? '恢复这趟旅行' : '归档这趟旅行'}</h3><p>{archived ? '恢复后按当前日期放回即将出发、正在旅行或过去的安排；已有日程会保留。' : '归档后可在“过去与归档”中回看并恢复，已有日程和费用记录会保留。'}</p><p>已有未采用建议会因旅行版本变化而需要重新核对。</p>{archiveVersion !== trip.version && <p role="alert">旅行已有新版本，请重新打开归档操作并核对。</p>}<div className="trip-management-actions"><button disabled={disabled || archiveVersion !== trip.version} onClick={() => void run(() => repository.setTripArchived(trip.id, archiveVersion!, !archived), archived ? '旅行已恢复，阶段按当前日期更新。' : '旅行已归档，可随时恢复。')}>{archived ? '确认恢复旅行' : '确认归档旅行'}</button><button disabled={saving} onClick={() => setArchiveReview(false)}>暂不操作</button></div></div>}
    {error && <p role="alert">{error}<button onClick={() => void refresh()}>重新读取旅行</button></p>}{notice && <p role="status">{notice}</p>}
  </section>;
}
