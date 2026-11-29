import {useCallback,useEffect,useRef,useState} from 'react';
import {checkTripUpdates,decideTripUpdate,getTripUpdates,setTripUpdatePolicy,type TripUpdate,type TripUpdatesData,type UpdateStop} from './tripUpdatesApi';
import './TripUpdates.css';

function shortDate(value: string) {
  const [, month, day] = value.split('-');
  return Number(month) + ' 月 ' + Number(day) + ' 日';
}
function stop(value: UpdateStop | null) {
  return value ? shortDate(value.date) + ' ' + value.time.slice(0,5) + ' · ' + value.name +
    ' · ' + value.duration_minutes + ' 分钟' + (value.estimated_cost_fen === null ? '' : ' · 预计 ¥' + (value.estimated_cost_fen/100).toFixed(2))
    : '这时没有安排';
}
const isHistory = (item: TripUpdate) => ['accepted', 'dismissed', 'undone', 'unchanged'].includes(item.status);
const headings: Record<string, string> = {
  suggested: '可能影响当天安排', planning: '正在找合适的安排', ready: '有一份调整建议',
  needs_attention: '这份建议暂不能采用', accepted: '已采用调整', dismissed: '已保留原安排',
  undone: '已恢复原安排', unchanged: '已保留原安排',
};

export function TripUpdates({tripId,tripVersion,onChanged,actionableOnly=false}:{tripId:string;tripVersion:number;onChanged:()=>Promise<void>|void;actionableOnly?:boolean}){
 const [data,setData]=useState<TripUpdatesData|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[confirm,setConfirm]=useState(false),[expanded,setExpanded]=useState<{id:string;hash:string|null}|null>(null),[feedback,setFeedback]=useState('');
 const generation=useRef(0),identity=useRef(tripId);identity.current=tripId;
 const load=useCallback(async()=>{if(identity.current!==tripId)return;const token=++generation.current;try{const next=await getTripUpdates(tripId);if(token===generation.current&&identity.current===tripId){setData(next);setError('')}}catch(e){if(token===generation.current&&identity.current===tripId){setData(null);setExpanded(null);setError(e instanceof Error?e.message:'暂时无法读取旅行更新')}}},[tripId]);
 useEffect(()=>{setData(null);setExpanded(null);setConfirm(false);setBusy(false);setFeedback('');void load();void checkTripUpdates(tripId).then(()=>load()).catch(()=>{});return()=>{generation.current++}},[tripId,tripVersion,load]);
 useEffect(()=>{if(!data)return;const pending=data.check_status==='checking'||data.items.some(item=>item.status==='planning');if(!pending)return;const timer=window.setInterval(()=>void load(),4000);return()=>window.clearInterval(timer)},[data,load]);
 async function action(item:TripUpdate,which:'preview'|'accept'|'dismiss'|'undo'){
  if(busy)return;setBusy(true);setError('');const id=tripId;
  try{await decideTripUpdate(id,item,which,tripVersion);if(identity.current!==id)return;await load();if(which==='dismiss')setFeedback('已保留原安排。');if(which==='accept'||which==='undo')await onChanged()}
  catch(e){if(identity.current===id)setError(e instanceof Error?e.message:'操作暂未完成')}finally{if(identity.current===id)setBusy(false)}
 }
 async function policy(value:TripUpdatesData['policy']){if(!data||busy)return;setBusy(true);setError('');const id=tripId;try{await setTripUpdatePolicy(id,tripVersion,data.policy_version,value,confirm);if(identity.current!==id)return;setConfirm(false);await load()}catch(e){if(identity.current===id)setError(e instanceof Error?e.message:'授权暂未保存')}finally{if(identity.current===id)setBusy(false)}}
 async function recheck(){setBusy(true);setError('');const id=tripId;try{const result=await checkTripUpdates(id,true);if(identity.current!==id)return;await load();if(result.status==='not_due')setError('请在上次检查满5分钟后再核实；已有检查正在进行时请等待完成。正式安排保持原样。')}catch(e){if(identity.current===id)setError(e instanceof Error?e.message:'暂时无法核实天气')}finally{if(identity.current===id)setBusy(false)}}

 function renderUpdate(item: TripUpdate) {
   const done = isHistory(item);
   const stale = !done && item.base_trip_version !== tripVersion;
   const expired = !done && !!item.evidence_expires_at && Date.parse(item.evidence_expires_at) <= Date.now();
   const reviewed = expanded?.id === item.id && expanded.hash === item.presentation_hash;
   const canReview = !!item.review;
   const canAdopt = item.status === 'ready' && item.review?.complete && item.review.changes.length > 0;
   const outOfScope = item.status === 'needs_attention'
     ? item.review?.changes.find(change => change.before && !item.affected.some(activity => activity.id === change.before?.activity_id))
     : undefined;
   const noChange = item.review?.complete && !item.review.changes.length;
   const blockedReason = stale ? '日程已更新，请重新核对这份建议。'
     : expired ? '这份天气预报已过期。'
     : outOfScope?.before ? '建议改动了 ' + outOfScope.before.name + '，它不在这次受影响的活动里。'
     : noChange ? '这次检查没有找到需要改动的安排。'
     : item.status === 'needs_attention' ? '这份建议需要重新核对。你可以保留原安排，再请助手调整。' : '';
   return <article key={item.id} className="trip-update-card">
     <span className="trip-update-topic">{item.kind === 'weather' ? '天气提醒' : '偏好更新'}</span>
     <h3>{headings[item.status] ?? '查看旅行提醒'}</h3>
     {!done && <>
       {item.reason && <p>{item.reason}</p>}
       {!!item.affected.length && <ul className="trip-update-affected">{item.affected.map(activity =>
         <li key={activity.id}>{shortDate(activity.date)} {activity.scheduled_time.slice(0,5)} · <strong>{activity.name}</strong></li>
       )}</ul>}
       {blockedReason && <p className="trip-update-explanation">{blockedReason}</p>}
       {expired && <button type="button" disabled={busy} onClick={() => void recheck()}>重新核实天气</button>}
     </>}
     {done && item.status === 'accepted' && item.authorization.policy === 'low_risk_auto' && <p>已按你的授权自动调整。</p>}
     <div className="trip-updates-actions">
       {canReview && !noChange && <button type="button" aria-expanded={reviewed} onClick={() =>
         setExpanded(reviewed ? null : { id: item.id, hash: item.presentation_hash })
       }>{reviewed ? '收起变化' : '查看变化'}</button>}
       {!done && !reviewed && <button type="button" disabled={busy} onClick={() => void action(item, 'dismiss')}>保留原安排</button>}
     </div>
     {reviewed && item.review && <div className="trip-updates-diff">
       {item.review.changes.map((change, index) => <div key={index}>
         <p><b>原安排</b> {stop(change.before)}</p>
         <p><b>建议安排</b> {stop(change.after)}</p>
       </div>)}
       {item.review.warnings.map((warning, index) => <p key={index}>{warning.message || '这处变化仍需核对。'}</p>)}
       {!item.review.complete && <p>目前还无法核对全部变化。</p>}
     </div>}
     {!done && (!canReview || canAdopt || reviewed) && <div className="trip-updates-actions">
       {!canReview && item.status !== 'planning' && <button type="button" disabled={busy || stale || expired} onClick={() => void action(item, 'preview')}>看看怎么调整</button>}
       {canAdopt && <button type="button" className="trip-update-accept" disabled={busy || stale || expired || !reviewed} onClick={() => void action(item, 'accept')}>采用这份调整</button>}
       {reviewed && <button type="button" disabled={busy} onClick={() => void action(item, 'dismiss')}>保留原安排</button>}
     </div>}
     {item.status === 'accepted' && <div className="trip-updates-actions">
       <button type="button" disabled={busy || item.accepted_trip_version !== tripVersion} onClick={() => void action(item, 'undo')}>撤销这项调整</button>
       {item.accepted_trip_version !== tripVersion && <p>日程后来又有调整，原建议已无法撤销。</p>}
     </div>}
   </article>;
 }
 const pending = data?.items.filter(item => !isHistory(item)) ?? [];
 const history = data?.items.filter(isHistory) ?? [];
 if (actionableOnly && !pending.length && !feedback) return null;
 return <section className="trip-updates" aria-label="行程提醒">
   {error && <div className="trip-updates-error">
     <p role="alert">{error}</p>
     <button type="button" disabled={busy} onClick={() => void load()}>重试读取</button>
   </div>}
   {feedback && <p role="status">{feedback}</p>}
   {pending.length > 0 && <div className="trip-updates-list">{pending.map(renderUpdate)}</div>}
   {!actionableOnly && data && (data.check_message || data.check_status === 'unavailable') && <p className="trip-updates-status" role="status">
     {data.check_message || '本次天气检查暂不可用，请稍后重新核实。'}{data.check_status === 'unavailable' && <button type="button" disabled={busy} onClick={() => void recheck()}>重新核实天气</button>}
   </p>}
   {!actionableOnly && <details className="trip-update-settings">
     <summary>提醒记录与设置</summary>
     {!data && !error && <p role="status">正在读取旅行提醒…</p>}
     {data && <>
       {history.length > 0 && <div className="trip-updates-list">{history.map(renderUpdate)}</div>}
       <details>
         <summary>{data.policy === 'suggest' ? '调整方式 · 由我确认' : '调整方式 · 已开启自动调整'}</summary>
         <p>开启后，只会在同一天重排尚未开始的活动，或使用你已认可的备选。预约、固定时间、必去地点、日期和预算上限受保护。</p>
         <p>自动调整还需核实费用、步行路线和开放时间。资料不足时会交给你确认。</p>
         {!!data.opening_coverage?.length && <details>
           <summary>目前能核实的场馆与日期</summary>
           {data.opening_coverage.map(row => <p key={row.venue}>{row.venue} · {row.dates}。{row.message}</p>)}
         </details>}
         {data.policy === 'suggest' ? <>
           <label className="trip-updates-consent"><input type="checkbox" checked={confirm} onChange={event => setConfirm(event.target.checked)}/>仅对这趟旅行开启</label>
           <button type="button" disabled={!confirm || busy} onClick={() => void policy('low_risk_auto')}>开启自动调整</button>
         </> : <button type="button" disabled={busy} onClick={() => void policy('suggest')}>改回由我确认</button>}
       </details>
     </>}
   </details>}
 </section>;
}
