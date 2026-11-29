import { appStorage } from "../auth/runtime";
import { createRequestId } from "../utils/createRequestId";
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { amountInFen, expenseCategories, expenseRepository, type Expense, type ExpenseCategory, type PendingExpense } from '../data/expenseRepository';
import { errorMessage } from './journeyApi';

const money = (fen: number) => `¥${(fen / 100).toFixed(2)}`;
function localNow() {
  const date = new Date();
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}
// The caller keys this component by trip ID. Unresolved commands survive reloads;
// their original payload and idempotency key must be retried together.
export function TripExpenses({ tripId, onChanged }: { tripId: string; onChanged: () => void }) {
  const storageKey = `roamsync:pending-expense:${tripId}`;
  const [pending, setPending] = useState<PendingExpense | null>(() => {
    try { return JSON.parse(appStorage("local").getItem(storageKey) || 'null'); } catch { return null; }
  });
  const [open, setOpen] = useState(!!pending);
  const [items, setItems] = useState<Expense[]>([]);
  const [offset, setOffset] = useState(0);
  const [more, setMore] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [amount, setAmount] = useState('');
  const [category, setCategory] = useState<ExpenseCategory>('food');
  const [description, setDescription] = useState('');
  const [spentAt, setSpentAt] = useState(localNow);
  const [voidId, setVoidId] = useState<string | null>(null);
  const [reason, setReason] = useState('');
  const current = useRef(true);
  const working = useRef(false);
  useEffect(() => { current.current = true; return () => { current.current = false; }; }, []);
  async function read(nextOffset = 0) {
    const page = await expenseRepository.list(tripId, nextOffset);
    if (!current.current) return;
    setItems(previous => nextOffset === 0 ? page : Array.from(new Map([...previous, ...page].map(item => [item.id, item])).values()));
    setOffset(nextOffset + page.length); setMore(page.length === 20);
  }
  async function refresh(nextOffset = 0, refreshBudget = false) {
    if (working.current) return;
    working.current = true; setBusy(true); setError('');
    // Another client may have written without changing the trip version.
    // Invalidate totals immediately so a failed read cannot leave an old balance.
    if (refreshBudget) onChanged();
    try { await read(nextOffset); }
    catch (e) { if (current.current) setError(`明细读取失败：${errorMessage(e)}`); }
    finally { working.current = false; if (current.current) setBusy(false); }
  }
  useEffect(() => { if (open) void refresh(); }, [open]); // Component lifetime is one trip.
  async function submit(command: PendingExpense) {
    if (working.current) return;
    working.current = true; setBusy(true); setError(''); setNotice('');
    try {
      appStorage("local").setItem(storageKey, JSON.stringify(command));
      setPending(command);
      await expenseRepository.submit(tripId, command);
      appStorage("local").removeItem(storageKey);
      if (!current.current) return;
      setPending(null); setAmount(''); setDescription(''); setSpentAt(localNow()); setVoidId(null); setReason('');
      setNotice(command.kind === 'create' ? '费用已记账。' : '费用已作废，原记录保留供核对。');
      onChanged();
      try { await read(); }
      catch (e) { if (current.current) setError(`操作已保存，明细刷新失败：${errorMessage(e)}`); }
    } catch (e) {
      if (current.current) setError(`尚未确认操作结果，请重试同一笔：${errorMessage(e)}`);
    } finally { working.current = false; if (current.current) setBusy(false); }
  }
  function create(event: FormEvent) {
    event.preventDefault();
    const fen = amountInFen(amount);
    if (!fen || !description.trim() || !spentAt || !Number.isFinite(new Date(spentAt).getTime())) { setError('请输入大于0、最多两位小数的金额、消费说明和有效时间。'); return; }
    void submit({ kind: 'create', input: { idempotency_key: createRequestId(), amount_fen: fen, category, description: description.trim(), spent_at: new Date(spentAt).toISOString() } });
  }
  return <div className="trip-expenses">
    <button aria-expanded={open} onClick={() => setOpen(value => !value)}>费用明细与记账</button>
    {open && <>
      <p>按消费时间倒序显示。误记可以作废，再另记正确费用；作废记录不计入余额。</p>
      {pending ? <div role="status"><p>{pending.kind === 'create' ? `待核对记账：${money(pending.input.amount_fen)} · ${pending.input.description}` : `待核对作废：${pending.reason}`}。重试会核对同一笔操作。</p><button disabled={busy} onClick={() => void submit(pending)}>重试同一笔操作</button></div> : <form onSubmit={create} className="trip-management-form">
        <label>消费金额（元）<input inputMode="decimal" required value={amount} onChange={e => setAmount(e.target.value)} /></label>
        <label>消费类别<select value={category} onChange={e => setCategory(e.target.value as ExpenseCategory)}>{Object.entries(expenseCategories).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select></label>
        <label>消费说明<input required maxLength={500} value={description} onChange={e => setDescription(e.target.value)} /></label>
        <label>发生时间（本机时间）<input type="datetime-local" required value={spentAt} onChange={e => setSpentAt(e.target.value)} /></label>
        <button disabled={busy}>记一笔费用</button>
      </form>}
      {error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}
      <button disabled={busy} onClick={() => void refresh(0, true)}>刷新费用明细</button>
      {busy && <p role="status">正在处理费用…</p>}
      {!busy && !error && items.length === 0 && <p>还没有费用记录。</p>}
      <ul className="trip-expense-list">{items.map(item => <li key={item.id}>
        <strong>{money(item.amount_fen)} · {expenseCategories[item.category] || item.category} · {item.description}</strong>
        <p><time dateTime={item.spent_at}>{new Date(item.spent_at).toLocaleString('zh-CN')}</time>{item.voided_at ? ` · 已作废：${item.void_reason}` : ''}</p>
        {!item.voided_at && <button disabled={busy || !!pending} onClick={() => { setVoidId(item.id); setReason(''); }}>作废「{item.description}」</button>}
        {voidId === item.id && !pending && <form onSubmit={e => { e.preventDefault(); if (reason.trim()) void submit({ kind: 'void', id: item.id, reason: reason.trim() }); }}>
          <label>作废原因<input required maxLength={500} value={reason} onChange={e => setReason(e.target.value)} /></label>
          <button disabled={busy || !reason.trim()}>确认作废这笔费用</button><button type="button" disabled={busy} onClick={() => setVoidId(null)}>保留费用</button>
        </form>}
      </li>)}</ul>
      {more && <button disabled={busy} onClick={() => void refresh(offset)}>加载更多费用</button>}
    </>}
  </div>;
}
