import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { TripExpenses } from './TripExpenses';
import { amountInFen, type Expense } from '../data/expenseRepository';

const row = { id: 'expense', trip_id: 'a', amount_fen: 1234, category: 'food', description: '午饭', spent_at: '2026-11-07T04:30:00Z', voided_at: null, void_reason: null } as Expense;
const json = (data: unknown) => new Response(JSON.stringify(data), { status: 200 });
beforeEach(() => localStorage.clear());
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
async function open() {
  fireEvent.click(screen.getByRole('button', { name: '费用明细与记账' }));
  await waitFor(() => expect(screen.getByRole('button', { name: '记一笔费用' })).toBeEnabled());
}
it('retries the original command after a lost response and reload, then clears the form even if refresh fails', async () => {
  const bodies: unknown[] = []; let failedRefresh = false;
  vi.stubGlobal('fetch', vi.fn(async (_url: string, init: RequestInit) => {
    if (init.method === 'POST') {
      bodies.push(JSON.parse(String(init.body)));
      if (bodies.length === 1) throw new Error('response lost');
      failedRefresh = true; return json({ ...row, duplicate: true });
    }
    if (failedRefresh) throw new Error('offline');
    return json([]);
  }));
  const changed = vi.fn(); const view = render(<TripExpenses tripId="a" onChanged={changed}/>);
  await open();
  fireEvent.change(screen.getByLabelText('消费金额（元）'), { target: { value: '12.34' } });
  fireEvent.change(screen.getByLabelText('消费说明'), { target: { value: '午饭' } });
  fireEvent.change(screen.getByLabelText('发生时间（本机时间）'), { target: { value: '2026-11-07T12:30' } });
  fireEvent.click(screen.getByRole('button', { name: '记一笔费用' }));
  await screen.findByText(/尚未确认操作结果/);
  expect(changed).not.toHaveBeenCalled(); view.unmount();
  render(<TripExpenses tripId="a" onChanged={changed}/>);
  const retry = await screen.findByRole('button', { name: '重试同一笔操作' });
  await waitFor(() => expect(retry).toBeEnabled()); fireEvent.click(retry);
  await screen.findByText(/操作已保存，明细刷新失败/);
  expect(bodies[1]).toEqual(bodies[0]); expect(bodies[0]).toMatchObject({ amount_fen: 1234, description: '午饭' });
  expect(screen.getByLabelText('消费金额（元）')).toHaveValue('');
  expect(changed).toHaveBeenCalledOnce(); expect(localStorage.getItem('roamsync:pending-expense:a')).toBeNull();
});
it('requires a reason and confirms a void while retaining its audit row', async () => {
  let voided = false; const commands: unknown[] = [];
  vi.stubGlobal('fetch', vi.fn(async (_url: string, init: RequestInit) => {
    if (init.method === 'PUT') { commands.push(JSON.parse(String(init.body))); voided = true; return json({ ...row, voided_at: 'now', void_reason: '重复记录' }); }
    return json([{ ...row, voided_at: voided ? 'now' : null, void_reason: voided ? '重复记录' : null }]);
  }));
  render(<TripExpenses tripId="a" onChanged={vi.fn()}/>); await open();
  fireEvent.click(await screen.findByRole('button', { name: '作废「午饭」' }));
  expect(screen.getByRole('button', { name: '确认作废这笔费用' })).toBeDisabled(); expect(commands).toHaveLength(0);
  fireEvent.change(screen.getByLabelText('作废原因'), { target: { value: '重复记录' } });
  fireEvent.click(screen.getByRole('button', { name: '确认作废这笔费用' }));
  await screen.findByText(/已作废：重复记录/);
  expect(commands).toEqual([{ reason: '重复记录' }]); expect(screen.queryByRole('button', { name: '作废「午饭」' })).toBeNull();
});
it('keeps pending commands isolated by trip and ignores a late page from an unmounted trip', async () => {
  let finish: (value: Response) => void = () => {};
  vi.stubGlobal('fetch', vi.fn((url: string) => url.includes('/a/') ? new Promise<Response>(resolve => { finish = resolve; }) : Promise.resolve(json([]))));
  const view = render(<TripExpenses key="a" tripId="a" onChanged={vi.fn()}/>);
  fireEvent.click(screen.getByRole('button', { name: '费用明细与记账' }));
  view.rerender(<TripExpenses key="b" tripId="b" onChanged={vi.fn()}/>); await open();
  finish(json([row])); await waitFor(() => expect(screen.getByText('还没有费用记录。')).toBeVisible());
  expect(screen.queryByText(/午饭/)).toBeNull();
});
it('rejects fractional cents and preserves exact decimal cents', () => {
  expect(amountInFen('0.29')).toBe(29); expect(amountInFen('12.01')).toBe(1201);
  for (const text of ['0', '-1', '1.001', '1e5', 'Infinity', '9007199254740993']) expect(amountInFen(text)).toBeNull();
});
