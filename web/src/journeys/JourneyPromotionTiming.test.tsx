import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {MemoryRouter} from 'react-router-dom';
import {JourneyPromotion} from './JourneyPromotion';
import {DraftPromotionRepository} from '../data/draftPromotionRepository';
import type {Draft} from '../data/draftRepository';

afterEach(()=>{cleanup();sessionStorage.clear();vi.unstubAllGlobals();});
const json=(body:unknown,status=200)=>new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}});

it('displays the source-bound daily frame and lunch before confirming a form itinerary',async()=>{
  const draft:Draft={id:'timing-draft',city:'苏州',title:'午后慢游',day_count:1,requirements:'下午平江路，午餐12点到13点',
    version:1,status:'active',saved:true,updated_at:'2026-11-12',runs:[],plan:{days:[{day_index:1,title:'一天',items:[{name:'平江路',note:'',place_id:null,identity_status:'unknown'}]}]}};
  const plan={id:'prepared',draft_id:draft.id,draft_version:1,title:draft.title,city:'苏州',end_date:'2026-11-21',
    prepared_hash:'hash',expires_at:'2099-01-01T00:00:00Z',requirements:draft.requirements,
    constraints:{start_date:'2026-11-21',total_budget_fen:200000,daily_budget_fen:200000,transport_mode:'walk',daily_start_time:'09:00:00',daily_end_time:'17:00:00',max_walking_minutes:60},
    activities:[{ref:'visit',day_date:'2026-11-21',name:'平江路',planned_start_time:'13:00:00',duration_minutes:90,estimated_cost_fen:10000,cost_nature:'planning_estimate',note:'',place_id:'place'}],
    windows:[{ref:'lunch',day_date:'2026-11-21',label:'午餐休息',start_time:'12:00:00',end_time:'13:00:00',note:''}],routes:[],coverage:{checked:[],missing:[],blockers:[]}};
  vi.stubGlobal('fetch',vi.fn(async(url:string)=>json(url.endsWith('/promotions')?[]:plan)));
  render(<MemoryRouter><JourneyPromotion draft={draft} disabled={false}/></MemoryRouter>);
  fireEvent.change(screen.getByLabelText('出发日期'),{target:{value:'2026-11-21'}});
  fireEvent.change(screen.getByLabelText('总预算（元，可留空）'),{target:{value:'2000'}});
  fireEvent.click(screen.getByRole('button',{name:'查看日期和完整方案'}));
  expect(await screen.findByText('预留时段：12:00–13:00 午餐休息')).toBeVisible();
  expect(screen.getByText(/每日09:00–17:00/)).toBeVisible();
  expect(screen.getByText('13:00 平江路')).toBeVisible();
  expect(screen.getByRole('button',{name:'确认创建并采用这份日程'})).toBeEnabled();
});

it('preserves the actual validation reason instead of a generic date-budget error',async()=>{
  vi.stubGlobal('fetch',vi.fn(async()=>json({detail:[{msg:'Value error, 每日预算不能超过总预算'}]},422)));
  await expect(new DraftPromotionRepository().preview('draft',{expected_version:1,start_date:'2026-11-21',
    total_budget_fen:200000,daily_budget_fen:300000,transport_mode:'walk',duration_minutes:90,unknown_cost_estimate_fen:10000}))
    .rejects.toThrow('每日预算不能超过总预算');
});
