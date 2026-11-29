import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {TripUpdates} from './TripUpdates';
import * as api from './tripUpdatesApi';
import type {TripUpdate,TripUpdatesData} from './tripUpdatesApi';
vi.mock('./tripUpdatesApi',()=>({getTripUpdates:vi.fn(),checkTripUpdates:vi.fn(),setTripUpdatePolicy:vi.fn(),decideTripUpdate:vi.fn()}));
const stop={activity_id:'a',place_id:'p',name:'公园',date:'2030-10-27',time:'10:00',duration_minutes:60,estimated_cost_fen:0,locked:false};
const item:TripUpdate={id:'u',kind:'weather',status:'ready',reason:'活动时段降雨概率达到60%，不代表一定下雨。',base_trip_version:3,affected:[{id:'a',name:'公园',date:stop.date,scheduled_time:'10:00'}],auto_blockers:[],evidence_expires_at:'2030-10-27T02:00:00Z',created_at:'2030-10-26T00:00:00Z',accepted_trip_version:null,run_status:'awaiting_confirmation',presentation_hash:'h'.repeat(64),review:{complete:true,changes:[{kind:'change',before:stop,after:{...stop,time:'14:00'}}],warnings:[]},authorization:{},preference_changes:null};
const data:TripUpdatesData={policy:'suggest',policy_version:1,authorized_at:null,last_checked_at:null,next_check_at:'2030-10-27T00:00:00Z',check_status:'suggested',check_message:'已生成影响建议',items:[item]};
beforeEach(()=>{vi.mocked(api.getTripUpdates).mockResolvedValue(data);vi.mocked(api.checkTripUpdates).mockResolvedValue({status:'not_due'});vi.mocked(api.decideTripUpdate).mockResolvedValue({});vi.mocked(api.setTripUpdatePolicy).mockResolvedValue({})});
afterEach(()=>{cleanup();vi.clearAllMocks()});

it.each([
 ['not_applicable','这是历史行程，不提供历史天气预报。'],
 ['outside_forecast','行程尚未进入未来七天的预报覆盖范围，临近出发时再核实天气。'],
])('explains %s without offering an ineffective weather retry',async(status,message)=>{
 vi.mocked(api.getTripUpdates).mockResolvedValue({...data,check_status:status,check_message:message,items:[]});
 render(<TripUpdates tripId="trip" tripVersion={3} onChanged={vi.fn()}/>);
 expect(await screen.findByText(message)).toBeVisible();
 expect(screen.queryByRole('button',{name:'重新核实天气'})).not.toBeInTheDocument();
});

it.each(['ready','unchanged'])('explains a no-op preview and does not offer adoption (%s)',async status=>{
 vi.mocked(api.getTripUpdates).mockResolvedValue({...data,items:[{...item,status,review:{complete:true,changes:[],warnings:[]},auto_blockers:status==='unchanged'?['本次预览没有可采用的活动变更，已保留原安排，无需采用。']:[]}]});
 render(<TripUpdates tripId="trip" tripVersion={3} onChanged={vi.fn()}/>);
 if(status==='unchanged') {
   fireEvent.click(screen.getByText('提醒记录与设置'));
   await screen.findByRole('heading',{name:'已保留原安排'});
 } else await screen.findByText('这次检查没有找到需要改动的安排。');
 expect(screen.queryByRole('button',{name:'采用这份调整'})).toBeNull();
 if(status==='unchanged')expect(screen.queryByRole('button',{name:'看看怎么调整'})).toBeNull();
 expect(api.decideTripUpdate).not.toHaveBeenCalled();
});

it('shows server-declared dated coverage without claiming current opening',async()=>{
 vi.mocked(api.getTripUpdates).mockResolvedValue({...data,opening_coverage:[{venue:'南京博物院',dates:'2026-10-01 至 2026-10-07',message:'不代表有票、预约成功或此刻营业。'}]});
 render(<TripUpdates tripId="trip" tripVersion={3} onChanged={vi.fn()}/>);
 fireEvent.click(screen.getByText('提醒记录与设置'));
 fireEvent.click(await screen.findByText('调整方式 · 由我确认'));
 fireEvent.click(screen.getByText('目前能核实的场馆与日期'));
 expect(screen.getByText(/南京博物院 · 2026-10-01 至 2026-10-07/)).toBeVisible();
 expect(screen.getByText(/不代表有票、预约成功或此刻营业/)).toBeVisible();
});

it('checks on opening and requires reviewing before adoption through the bound API',async()=>{
 const changed=vi.fn();render(<TripUpdates tripId="trip" tripVersion={3} onChanged={changed}/>);
 const accept=await screen.findByRole('button',{name:'采用这份调整'});expect(accept).toBeDisabled();expect(api.checkTripUpdates).toHaveBeenCalledWith('trip');
 fireEvent.click(screen.getByRole('button',{name:'查看变化'}));expect(screen.getByText(/10 月 27 日 14:00/)).toBeVisible();
 fireEvent.click(accept);await waitFor(()=>expect(api.decideTripUpdate).toHaveBeenCalledWith('trip',item,'accept',3));await waitFor(()=>expect(changed).toHaveBeenCalledOnce());
});
it('keeps the original plan and does not call adoption or refresh the saved trip',async()=>{
 const changed=vi.fn();render(<TripUpdates tripId="trip" tripVersion={3} onChanged={changed}/>);
 fireEvent.click(await screen.findByRole('button',{name:'保留原安排'}));await waitFor(()=>expect(api.decideTripUpdate).toHaveBeenCalledWith('trip',item,'dismiss',3));expect(changed).not.toHaveBeenCalled();
});
it('requires explicit per-trip scope consent and shows limited actual coverage',async()=>{
 render(<TripUpdates tripId="trip" tripVersion={3} onChanged={vi.fn()}/>);fireEvent.click(screen.getByText('提醒记录与设置'));
 fireEvent.click(await screen.findByText('调整方式 · 由我确认'));
 const enable=screen.getByRole('button',{name:'开启自动调整'});expect(enable).toBeDisabled();expect(screen.getByText(/自动调整还需核实费用、步行路线和开放时间/)).toBeVisible();
 fireEvent.click(screen.getByRole('checkbox'));fireEvent.click(enable);await waitFor(()=>expect(api.setTripUpdatePolicy).toHaveBeenCalledWith('trip',3,1,'low_risk_auto',true));
});
it('blocks stale and expired candidates and prevents undo overwriting later changes',async()=>{
 vi.mocked(api.getTripUpdates).mockResolvedValue({...data,items:[{...item,evidence_expires_at:'2020-01-01T00:00:00Z'},{...item,id:'accepted',status:'accepted',accepted_trip_version:2}]});
 render(<TripUpdates tripId="trip" tripVersion={3} onChanged={vi.fn()}/>);
 expect(await screen.findByRole('button',{name:'采用这份调整'})).toBeDisabled();fireEvent.click(screen.getByText('提醒记录与设置'));expect(screen.getByRole('button',{name:'撤销这项调整'})).toBeDisabled();expect(screen.getByText(/原建议已无法撤销/)).toBeVisible();
});
it('offers an explicit bounded retry after the first weather lookup failed without a suggestion',async()=>{
 vi.mocked(api.getTripUpdates).mockResolvedValue({...data,check_status:'unavailable',check_message:'本次天气检查暂不可用',items:[]});
 const changed=vi.fn();render(<TripUpdates tripId="trip" tripVersion={3} onChanged={changed}/>);
 const retry=await screen.findByRole('button',{name:'重新核实天气'});
 expect(screen.getByText('本次天气检查暂不可用')).toBeVisible();
 fireEvent.click(retry);await waitFor(()=>expect(api.checkTripUpdates).toHaveBeenCalledWith('trip',true));
 expect(await screen.findByRole('alert')).toHaveTextContent('上次检查满5分钟');
 expect(api.decideTripUpdate).not.toHaveBeenCalled();expect(changed).not.toHaveBeenCalled();
});
