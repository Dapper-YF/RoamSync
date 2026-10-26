import {assistantRequest} from '../product/arrangementApi';

export type UpdateStop = {activity_id:string|null;place_id:string;name:string;date:string;time:string;duration_minutes:number;estimated_cost_fen:number|null;locked:boolean};
export type UpdateReview = {complete:boolean;changes:{kind:string;before:UpdateStop|null;after:UpdateStop|null}[];warnings:{message?:string}[]};
export type TripUpdate = {id:string;kind:string;status:string;reason:string;base_trip_version:number;affected:{id:string;name:string;date:string;scheduled_time:string}[];
  auto_blockers:string[];evidence_expires_at:string|null;created_at:string;accepted_trip_version:number|null;run_status:string|null;
  presentation_hash:string|null;review:UpdateReview|null;authorization:Record<string,unknown>;preference_changes:Record<string,{before:unknown;after:unknown}>|null};
export type TripUpdatesData = {policy:'suggest'|'low_risk_auto';policy_version:number;authorized_at:string|null;last_checked_at:string|null;next_check_at:string;
  check_status:string;check_message:string;items:TripUpdate[]};
const endpoint=(id:string)=>`/trips/${encodeURIComponent(id)}/updates`;
export const getTripUpdates=(id:string)=>assistantRequest<TripUpdatesData>(endpoint(id));
export const checkTripUpdates=(id:string,refreshExpired=false)=>assistantRequest<{status:string}>(`${endpoint(id)}/check`,{method:'POST',body:JSON.stringify({refresh_expired:refreshExpired})});
export const setTripUpdatePolicy=(id:string,version:number,policyVersion:number,policy:TripUpdatesData['policy'],confirmScope:boolean)=>assistantRequest(`${endpoint(id)}/policy`,{
  method:'PUT',body:JSON.stringify({policy,expected_trip_version:version,expected_policy_version:policyVersion,confirm_scope:confirmScope})});
export const decideTripUpdate=(id:string,update:TripUpdate,action:'preview'|'accept'|'dismiss'|'undo',version:number)=>assistantRequest(`${endpoint(id)}/${encodeURIComponent(update.id)}/${action}`,{
  method:'POST',body:JSON.stringify({expected_trip_version:version,presentation_hash:update.presentation_hash})});
