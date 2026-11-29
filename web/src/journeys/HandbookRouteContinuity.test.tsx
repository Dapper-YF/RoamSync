import {cleanup, fireEvent, render, screen, within} from '@testing-library/react';
import {afterEach, beforeEach, expect, it, vi} from 'vitest';
import {MemoryRouter} from 'react-router-dom';
import type {Activity, DayPlan, Trip} from '../domain/types';
import {HandbookJourney} from './HandbookJourney';

const park:Activity={id:'park',placeId:'park-place',name:'人民公园',originalName:'人民公园',category:'sight',neighborhood:'',importance:'normal',version:1,updatedAt:'2099-11-01T00:00:00Z',source:{id:'source',title:'测试地点',url:'',provider:'test',queriedAt:'2099-11-01T00:00:00Z',confidence:'high'},scheduledTime:'10:00',durationMinutes:60,coordinates:[104.057,30.657],estimatedCostFen:0,status:'planned',scheduleLocked:true};
const lane:Activity={...park,id:'lane',placeId:'lane-place',name:'宽窄巷子',originalName:'宽窄巷子',scheduledTime:'13:30',scheduleLocked:false};
const day={id:'day',tripId:'trip',date:'2099-11-09',label:'第一天',activities:[park,lane],routeLegs:[{id:'leg',fromActivityId:park.id,toActivityId:lane.id,mode:'walk',durationMinutes:15,distanceMeters:1121,isEstimated:false,provider:'AMap Route 2.0'}]} as DayPlan;
const free={id:'lunch',kind:'free_window',label:'午饭留白',day_date:day.date,start:'12:00',end:'13:00',activity_id:null};
beforeEach(()=>{
  vi.stubGlobal('fetch',vi.fn(async(input:RequestInfo|URL)=>{
    const url=String(input);
    const payload=url.endsWith('/arrangement-items')?{items:[free]}:url.endsWith('/updates/check')?{status:'not_due'}:
      url.endsWith('/updates')?{policy:'suggest',policy_version:1,authorized_at:null,last_checked_at:null,next_check_at:'2099-11-09T00:00:00Z',check_status:'no_impact',check_message:'暂无明显天气影响',items:[]}:{version:1,records:[]};
    return new Response(JSON.stringify(payload),{status:200,headers:{'Content-Type':'application/json'}});
  }));
});
afterEach(()=>{cleanup();localStorage.clear();sessionStorage.clear();vi.unstubAllGlobals()});

function mount(){
  render(<MemoryRouter><HandbookJourney trip={{id:'trip',title:'路线连续性',destination:'成都',startDate:day.date,endDate:day.date,version:4,status:'upcoming'} as Trip}
    days={[day]} places={[]} runs={[]} revisions={[]} selection={day.id} selectDay={vi.fn()}
    busy={false} error="" notice="" refresh={vi.fn()} perform={vi.fn()} execution={null}
    progress={null} executionAction={vi.fn()}/></MemoryRouter>);
}

it('shows the actual route to the next place when deliberate free time lies between stops',async()=>{
  mount();
  await screen.findByRole('heading',{name:'午饭留白'});
  const timeline = screen.getByRole('list', {name:'当天时间轴'});
  expect(within(timeline).getAllByRole('heading').map(heading => heading.textContent))
    .toEqual(['人民公园', '午饭留白', '前往 宽窄巷子 · 步行约 15 分钟', '宽窄巷子']);
});

it('reveals the day map from the stop and keeps the timeline visible',async()=>{
  mount();
  await screen.findByRole('heading',{name:'午饭留白'});
  const stop=screen.getByRole('heading',{name:'宽窄巷子'}).closest('li')!;
  expect(within(stop).queryByRole('button',{name:'查询路线'})).not.toBeInTheDocument();
  expect(screen.getByRole('button',{name:/^地图$/})).toHaveAttribute('aria-expanded','false');
  fireEvent.click(within(stop).getByRole('button',{name:'在地图上查看宽窄巷子'}));
  expect(screen.getByRole('region',{name:'旅行地图'})).toBeVisible();
  expect(screen.getByRole('list',{name:'当天时间轴'})).toBeVisible();
  fireEvent.click(screen.getByRole('button',{name:'收起地图'}));
  expect(screen.queryByRole('region',{name:'旅行地图'})).not.toBeInTheDocument();
});
