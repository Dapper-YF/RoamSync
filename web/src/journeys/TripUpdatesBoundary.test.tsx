import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {TripUpdates} from './TripUpdates';
import {parseTripUpdates,type TripUpdatesData} from './tripUpdatesApi';

const valid:TripUpdatesData={policy:'suggest',policy_version:1,authorized_at:null,last_checked_at:null,next_check_at:'2099-11-09T00:00:00Z',check_status:'no_impact',check_message:'检查已完成',items:[]};
afterEach(()=>{cleanup();vi.unstubAllGlobals()});

it.each([null,{},[],{version:1,records:[]},{...valid,items:undefined},{...valid,items:null},
  {...valid,items:[{id:'incomplete'}]},{...valid,policy_version:0},{...valid,next_check_at:'bad date'}])(
  'rejects incomplete API data instead of manufacturing an empty successful response: %j',payload=>{
    expect(()=>parseTripUpdates(payload)).toThrow(/信息不完整/);
  });

it('contains a missing items response inside the real component and retries through the real API',async()=>{
  let payload:unknown={...valid};delete (payload as Record<string,unknown>).items;
  const fetcher=vi.fn(async(input:RequestInfo|URL)=>new Response(JSON.stringify(String(input).endsWith('/updates/check')?{status:'not_due'}:payload),{status:200,headers:{'Content-Type':'application/json'}}));
  vi.stubGlobal('fetch',fetcher);
  render(<main><h1>已保存的手册安排</h1><TripUpdates tripId="trip" tripVersion={3} onChanged={vi.fn()}/></main>);
  expect(await screen.findByRole('alert')).toHaveTextContent('旅行更新返回的信息不完整');
  expect(screen.getByRole('heading',{name:'已保存的手册安排'})).toBeVisible();
  expect(screen.queryByText('暂无需要你处理的更新。已保存的安排保持原样。')).not.toBeInTheDocument();
  expect(screen.queryByRole('button',{name:'采用这份调整'})).not.toBeInTheDocument();
  payload=valid;fireEvent.click(screen.getByRole('button',{name:'重试读取'}));
  fireEvent.click(screen.getByText('提醒记录与设置'));
  expect(await screen.findByText('检查已完成')).toBeVisible();
  await waitFor(()=>expect(screen.queryByRole('alert')).not.toBeInTheDocument());
  expect(screen.getByRole('heading',{name:'已保存的手册安排'})).toBeVisible();
  expect(fetcher.mock.calls.filter(([url])=>String(url).endsWith('/updates')).length).toBeGreaterThanOrEqual(2);
});

it('invalid nested review or activity fields cannot reach rendering or adoption controls',()=>{
  const item={id:'u',kind:'weather',status:'ready',reason:'可能降雨',base_trip_version:3,affected:[{id:'a',name:'公园',date:'2099-11-09',scheduled_time:'10:00'}],auto_blockers:[],evidence_expires_at:null,created_at:'2099-11-08T00:00:00Z',accepted_trip_version:null,run_status:'awaiting_confirmation',presentation_hash:'a'.repeat(64),review:null,authorization:{},preference_changes:null};
  expect(parseTripUpdates({...valid,items:[item]}).items).toHaveLength(1);
  expect(()=>parseTripUpdates({...valid,items:[{...item,affected:[{id:'a',name:'公园',date:'2099-11-09'}]}]})).toThrow(/信息不完整/);
  expect(()=>parseTripUpdates({...valid,items:[{...item,review:{complete:true,changes:[],warnings:null}}]})).toThrow(/信息不完整/);
  expect(()=>parseTripUpdates({...valid,items:[{...item,authorization:null}]})).toThrow(/信息不完整/);
});
