import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { TripBudget, TripManagement } from './TripManagement';
import type { Activity, DayPlan, Trip } from '../domain/types';

const trip: Trip = { id: 'trip', title: '成都慢游', destination: '成都', startDate: '2099-11-01', endDate: '2099-11-02', totalBudgetFen: 80000, dailyBudgetFen: 40000, currency: 'CNY', accommodation: '原酒店', accommodationPoiId: 'old-hotel', accommodationCoordinates: [104, 30], version: 7 };
const activity = { id: 'a', name: '已预约博物馆', scheduledTime: '10:00', scheduleLocked: true, estimatedCostFen: 0, status: 'planned' } as Activity;
const days: DayPlan[] = [{ id: 'day1', tripId: 'trip', date: '2099-11-01', label: '第一天', theme: '', activities: [] }, { id: 'day2', tripId: 'trip', date: '2099-11-02', label: '第二天', theme: '', activities: [activity] }];
const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } });
const dto = { id: 'trip', title: '成都慢游', destination: '成都', start_date: trip.startDate, end_date: trip.endDate, version: 8 };
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it('reviews every existing and new date, keeps original dates, and requires explicit removal confirmation before PUT', async () => {
  const fetcher = vi.fn(async () => json(dto)); vi.stubGlobal('fetch', fetcher);
  const refresh = vi.fn(async () => {});
  render(<TripManagement trip={trip} days={days} busy={false} refresh={refresh}/>);
  fireEvent.click(screen.getByRole('button', { name: '编辑旅行信息' }));
  fireEvent.change(screen.getByLabelText('出发日期'), { target: { value: '2099-10-31' } });
  fireEvent.change(screen.getByLabelText('结束日期'), { target: { value: '2099-11-01' } });
  fireEvent.click(screen.getByRole('button', { name: '核对修改影响' }));
  expect(screen.getByText('2099-11-01 · 保留原日程')).toBeVisible();
  expect(screen.getByText('2099-11-02 · 将移除这一天')).toBeVisible();
  expect(screen.getByText('2099-10-31 · 新增空白日')).toBeVisible();
  expect(screen.getByText(/10:00 已预约博物馆（固定时间／预约）/)).toBeVisible();
  expect(fetcher).not.toHaveBeenCalled();
  expect(screen.getByRole('button', { name: '确认日期影响并保存' })).toBeDisabled();
  fireEvent.click(screen.getByRole('checkbox', { name: /我已核对，将移除1天及其中1个已排活动/ }));
  fireEvent.click(screen.getByRole('button', { name: '确认日期影响并保存' }));
  await screen.findByText('旅行信息已保存。');
  expect(fetcher.mock.calls).toHaveLength(1);
  const [url, init] = fetcher.mock.calls[0] as unknown as [string, RequestInit];
  expect(url).toBe('/api/v1/trips/trip'); expect(init.method).toBe('PUT');
  expect(JSON.parse(String(init.body))).toEqual({ version: 7, title: trip.title, confirm_day_removal: true, start_date: '2099-10-31', end_date: '2099-11-01' });
  expect(refresh).toHaveBeenCalledOnce();
});

it('clears old accommodation identity when renaming and retains user input after a version conflict', async () => {
  const fetcher = vi.fn(async () => json({ detail: 'changed' }, 409)); vi.stubGlobal('fetch', fetcher);
  render(<TripManagement trip={trip} days={days} busy={false} refresh={vi.fn(async () => {})}/>);
  fireEvent.click(screen.getByRole('button', { name: '编辑旅行信息' }));
  fireEvent.change(screen.getByLabelText('住宿名称'), { target: { value: '新住处' } });
  fireEvent.change(screen.getByLabelText('旅行名称'), { target: { value: '新的旅行名' } });
  fireEvent.click(screen.getByRole('button', { name: '核对修改影响' }));
  fireEvent.click(screen.getByRole('button', { name: '确认保存旅行信息' }));
  await screen.findByText(/旅行已在别处变化/);
  expect(screen.getByLabelText('住宿名称')).toHaveValue('新住处');
  expect(screen.getByLabelText('旅行名称')).toHaveValue('新的旅行名');
  const body = JSON.parse(String((fetcher.mock.calls[0] as unknown as [string, RequestInit])[1].body));
  expect(body).toMatchObject({ version: 7, accommodation: '新住处', accommodation_poi_id: '', accommodation_longitude: null, accommodation_latitude: null, accommodation_address: '', accommodation_district: '' });
  expect(body).not.toHaveProperty('start_date');
});

it('does not submit a review against a newly read trip version', () => {
  const fetcher = vi.fn(); vi.stubGlobal('fetch', fetcher);
  const props = { trip, days, busy: false, refresh: vi.fn(async () => {}) };
  const view = render(<TripManagement {...props}/>);
  fireEvent.click(screen.getByRole('button', { name: '编辑旅行信息' }));
  fireEvent.change(screen.getByLabelText('旅行名称'), { target: { value: '保留的输入' } });
  fireEvent.click(screen.getByRole('button', { name: '核对修改影响' }));
  view.rerender(<TripManagement {...props} trip={{ ...trip, version: 8 }}/>);
  expect(screen.getByLabelText('旅行名称')).toHaveValue('保留的输入');
  expect(screen.getByRole('button', { name: '确认保存旅行信息' })).toBeDisabled();
  expect(fetcher).not.toHaveBeenCalled();
});

it.each([false, true])('confirms archive/restore before a version-fenced command (archived=%s)', async archived => {
  const fetcher = vi.fn(async () => json(dto)); vi.stubGlobal('fetch', fetcher);
  render(<TripManagement trip={{ ...trip, status: archived ? 'archived' : 'upcoming' }} days={days} busy={false} refresh={vi.fn(async () => {})}/>);
  fireEvent.click(screen.getByRole('button', { name: archived ? '恢复归档旅行' : '归档旅行' }));
  expect(fetcher).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: archived ? '确认恢复旅行' : '确认归档旅行' }));
  await waitFor(() => expect(fetcher).toHaveBeenCalledOnce());
  const [url, init] = fetcher.mock.calls[0] as unknown as [string, RequestInit];
  expect(url).toBe(`/api/v1/trips/trip/${archived ? 'restore' : 'management/archive'}`);
  expect(JSON.parse(String(init.body))).toEqual({ version: 7 });
});

it('separates activity estimates, actual expense records, and unknown costs instead of presenting zero as verified free', async () => {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => json(url.endsWith('/planning-budget') ? { trip_id: 'trip', total_planned_fen: 12000, total_remaining_fen: 68000, days: [{ day_plan_id: 'day2', date: '2099-11-02', planned_fen: 12000, remaining_fen: 28000, ratio: .3, status: 'comfortable' }] } : { trip_id: 'trip', total_budget_fen: 80000, daily_budget_fen: 40000, total_spent_fen: 2500, total_remaining_fen: 77500, today_spent_fen: 2500, today_remaining_fen: 37500, local_date: '2099-11-02' })));
  render(<TripBudget trip={trip} days={days}/>);
  expect(await screen.findByText('¥120', { selector: 'dd' })).toBeVisible();
  expect(screen.getByText('¥25')).toBeVisible();
  expect(screen.getByText(/1个活动的费用为0或未提供估计，不能据此认定免费/)).toBeVisible();
  expect(screen.getByText(/住宿、往返交通、市内交通与餐饮若未计入活动金额/)).toBeVisible();
  expect(screen.getByText(/预算余额尚未扣除未记账和缺少估计的费用/)).toBeVisible();
});
