import {assistantRequest} from '../product/arrangementApi';

export type UpdateStop = {activity_id:string|null;place_id:string;name:string;date:string;time:string;duration_minutes:number;estimated_cost_fen:number|null;locked:boolean};
export type UpdateReview = {complete:boolean;changes:{kind:string;before:UpdateStop|null;after:UpdateStop|null}[];warnings:{message?:string}[]};
export type TripUpdate = {id:string;kind:string;status:string;reason:string;base_trip_version:number;affected:{id:string;name:string;date:string;scheduled_time:string}[];
  auto_blockers:string[];evidence_expires_at:string|null;created_at:string;accepted_trip_version:number|null;run_status:string|null;
  presentation_hash:string|null;review:UpdateReview|null;authorization:Record<string,unknown>;preference_changes:Record<string,{before:unknown;after:unknown}>|null};
export type TripUpdatesData = {policy:'suggest'|'low_risk_auto';policy_version:number;authorized_at:string|null;last_checked_at:string|null;next_check_at:string;
  check_status:string;check_message:string;items:TripUpdate[];opening_coverage?:{venue:string;dates:string;message:string}[]};
const endpoint=(id:string)=>`/trips/${encodeURIComponent(id)}/updates`;
const record=(value:unknown):value is Record<string,unknown>=>typeof value==='object'&&value!==null&&!Array.isArray(value);
const text=(value:unknown):value is string=>typeof value==='string';
const integer=(value:unknown):value is number=>typeof value==='number'&&Number.isSafeInteger(value)&&value>=1;
const nullableText=(value:unknown)=>value===null||text(value);
const timestamp=(value:unknown)=>text(value)&&Number.isFinite(Date.parse(value));
const nullableTimestamp=(value:unknown)=>value===null||timestamp(value);
const day=(value:unknown)=>text(value)&&/^\d{4}-\d{2}-\d{2}$/.test(value)&&Number.isFinite(Date.parse(value));
const clock=(value:unknown)=>text(value)&&/^(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d+)?)?$/.test(value);
const list=(value:unknown,valid:(item:unknown)=>boolean)=>Array.isArray(value)&&value.every(valid);
const stop=(value:unknown):boolean=>record(value)&&nullableText(value.activity_id)&&text(value.place_id)&&text(value.name)
  &&day(value.date)&&clock(value.time)&&integer(value.duration_minutes)
  &&(value.estimated_cost_fen===null||typeof value.estimated_cost_fen==='number'&&Number.isSafeInteger(value.estimated_cost_fen)&&value.estimated_cost_fen>=0)&&typeof value.locked==='boolean';
const review=(value:unknown):boolean=>value===null||record(value)&&typeof value.complete==='boolean'
  &&list(value.changes,item=>record(item)&&text(item.kind)&&(item.before===null||stop(item.before))&&(item.after===null||stop(item.after)))
  &&list(value.warnings,item=>record(item)&&(item.message===undefined||text(item.message)));
const update=(value:unknown):boolean=>record(value)&&text(value.id)&&['weather','preferences'].includes(String(value.kind))
  &&text(value.status)&&text(value.reason)&&integer(value.base_trip_version)&&timestamp(value.created_at)
  &&list(value.affected,item=>record(item)&&text(item.id)&&text(item.name)&&day(item.date)&&clock(item.scheduled_time))
  &&list(value.auto_blockers,text)&&nullableTimestamp(value.evidence_expires_at)
  &&(value.accepted_trip_version===null||integer(value.accepted_trip_version))&&nullableText(value.run_status)
  &&(value.presentation_hash===null||text(value.presentation_hash)&&/^[a-f0-9]{64}$/.test(value.presentation_hash))
  &&review(value.review)&&record(value.authorization)
  &&(value.preference_changes===null||record(value.preference_changes)&&Object.values(value.preference_changes).every(item=>record(item)&&'before' in item&&'after' in item));

export function parseTripUpdates(value:unknown):TripUpdatesData{
  if(record(value)&&value.opening_coverage!==undefined&&!list(value.opening_coverage,item=>record(item)&&text(item.venue)&&text(item.dates)&&text(item.message))) throw new Error('开放依据支持范围暂时无法读取，请刷新后重试。');
  if(!record(value)||!['suggest','low_risk_auto'].includes(String(value.policy))||!integer(value.policy_version)
    ||!nullableTimestamp(value.authorized_at)||!nullableTimestamp(value.last_checked_at)||!timestamp(value.next_check_at)
    ||!text(value.check_status)||!text(value.check_message)||!list(value.items,update)){
    throw new Error('旅行更新返回的信息不完整，暂时无法显示。请重试读取；已保存的旅行安排不受影响。');
  }
  return value as TripUpdatesData;
}
export const getTripUpdates=async(id:string)=>parseTripUpdates(await assistantRequest<unknown>(endpoint(id)));
export const checkTripUpdates=async(id:string,refreshExpired=false)=>{
  const value=await assistantRequest<unknown>(`${endpoint(id)}/check`,{method:'POST',body:JSON.stringify({refresh_expired:refreshExpired})});
  if(!record(value)||!['checking','not_due'].includes(String(value.status)))throw new Error('天气检查返回的信息不完整，请稍后重试。');
  return {status:value.status as string};
};
export const setTripUpdatePolicy=(id:string,version:number,policyVersion:number,policy:TripUpdatesData['policy'],confirmScope:boolean)=>assistantRequest(`${endpoint(id)}/policy`,{
  method:'PUT',body:JSON.stringify({policy,expected_trip_version:version,expected_policy_version:policyVersion,confirm_scope:confirmScope})});
export const decideTripUpdate=(id:string,update:TripUpdate,action:'preview'|'accept'|'dismiss'|'undo',version:number)=>assistantRequest(`${endpoint(id)}/${encodeURIComponent(update.id)}/${action}`,{
  method:'POST',body:JSON.stringify({expected_trip_version:version,presentation_hash:update.presentation_hash})});
