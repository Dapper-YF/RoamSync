import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { JourneysPage } from './JourneysPage';

const json = (data: unknown) => new Response(JSON.stringify(data), { headers: { 'Content-Type': 'application/json' } });
afterEach(() => { cleanup(); sessionStorage.clear(); vi.unstubAllGlobals(); });
const trips = [
  { id: 'upcoming', title: '成都待生成', destination: '成都', start_date: '2099-11-01', end_date: '2099-11-02', status: 'upcoming', activity_count: 0, arrangement_count: 0 },
  { id: 'past', title: '成都旧安排', destination: '成都', start_date: '2001-11-01', end_date: '2001-11-02', status: 'completed', activity_count: 2 },
  { id: 'archive', title: '成都Demo也保留', destination: '成都', start_date: '2099-11-01', end_date: '2099-11-02', status: 'archived', archived_at: '2026-10-26', activity_count: 1 },
];
const drafts = [{ id: 'draft', title: '成都草稿', city: '成都', requirements: '', status: 'active', day_count: 3 }];
const choose = (title: string) => screen.getByRole('button', { name: `查看${title}概览` });
const queryOption = (title: string) => screen.queryByRole('button', { name: `查看${title}概览` });

function mount() {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => json(url.endsWith('/trips') ? trips : url.endsWith('/drafts') ? drafts : [])));
  render(<MemoryRouter initialEntries={['/trips?search=1']}><JourneysPage/></MemoryRouter>);
}
it('switches between draft and saved previews while keeping archived trips in search', async () => {
  mount();
  await screen.findByRole('button', { name: '查看成都待生成概览' });
  const draftFilter = screen.getByRole('button', { name: '草稿' });
  const savedFilter = screen.getByRole('button', { name: '已保存' });
  fireEvent.click(draftFilter);
  expect(draftFilter).toHaveAttribute('aria-pressed', 'true');
  expect(screen.getByRole('link', { name: '查看完整行程' })).toHaveAttribute('href', '/drafts/draft');
  expect(queryOption('成都待生成')).toBeNull();
  fireEvent.click(savedFilter);
  expect(savedFilter).toHaveAttribute('aria-pressed', 'true');
  expect(queryOption('成都草稿')).toBeNull();
  fireEvent.click(choose('成都Demo也保留'));
  expect(choose('成都Demo也保留')).toHaveAttribute('aria-pressed', 'true');
  expect(screen.getByRole('link', { name: '查看完整行程' })).toHaveAttribute('href', '/trips/archive');
  fireEvent.change(screen.getByRole('searchbox', { name: '搜索行程' }), { target: { value: '成都' } });
  expect(screen.getByText('找到 4 个行程')).toBeVisible();
  for (const name of ['成都待生成', '成都旧安排', '成都Demo也保留', '成都草稿']) {
    expect(choose(name)).toBeVisible();
  }
  fireEvent.click(screen.getByRole('button', { name: '全部' }));
  expect(screen.getByRole('searchbox', { name: '搜索行程' })).toHaveValue('');
  expect(screen.getByRole('link', { name: '新建行程' })).toHaveAttribute('href', '/drafts/new');
});

it('reports no search matches with an immediate planning entry', async () => {
  mount();
  await screen.findByRole('button', { name: '查看成都待生成概览' });
  fireEvent.change(screen.getByRole('searchbox', { name: '搜索行程' }), { target: { value: '没有这样的目的地' } });
  expect(screen.getByText('没有与“没有这样的目的地”匹配的行程')).toBeVisible();
  expect(screen.getByRole('link', { name: '新建行程' })).toHaveAttribute('href', '/drafts/new');
  expect(queryOption('成都Demo也保留')).toBeNull();
});

it('isolates only reserved seed IDs while retaining suspiciously named personal trips', async()=>{
  const personal={...trips[0],id:'23e864e3-6348-4d40-9332-43fd94e7ea01',title:'测试验收成都Demo仍是我的旅行'};
  const reserved=[1,2,3].map(n=>({...trips[0],id:`00000000-0000-4000-8000-${String(n).padStart(12,'0')}`,title:`固定开发示例${n}`}));
  vi.stubGlobal('fetch',vi.fn(async(url:string)=>json(url.endsWith('/trips')?[personal,...reserved]:[])));
  render(<MemoryRouter initialEntries={['/trips']}><JourneysPage/></MemoryRouter>);
  expect(await screen.findByRole('heading', { name: personal.title })).toBeVisible();
  for(const trip of reserved)expect(screen.queryByText(trip.title)).toBeNull();
  expect(screen.getByRole('button', { name: '全部' })).toHaveAttribute('aria-pressed', 'true');
});
