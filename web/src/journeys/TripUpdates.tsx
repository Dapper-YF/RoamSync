import {useCallback,useEffect,useRef,useState} from 'react';
import {checkTripUpdates,decideTripUpdate,getTripUpdates,setTripUpdatePolicy,type TripUpdate,type TripUpdatesData,type UpdateStop} from './tripUpdatesApi';
import './TripUpdates.css';

function stop(value:UpdateStop|null){return value?`${value.date} ${value.time} · ${value.name} · ${value.duration_minutes}分钟${value.estimated_cost_fen===null?'':` · 预计¥${(value.estimated_cost_fen/100).toFixed(2)}`}`:'无安排'}
const states:Record<string,string>={suggested:'发现影响',planning:'正在准备修改预览',ready:'修改预览就绪',accepted:'已采用',dismissed:'已保留原案',undone:'已撤销调整',needs_attention:'需要你查看'};

export function TripUpdates({tripId,tripVersion,onChanged}:{tripId:string;tripVersion:number;onChanged:()=>Promise<void>|void}){
 const [data,setData]=useState<TripUpdatesData|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[confirm,setConfirm]=useState(false),[expanded,setExpanded]=useState<string|null>(null);
 const generation=useRef(0),identity=useRef(tripId);identity.current=tripId;
 const load=useCallback(async()=>{if(identity.current!==tripId)return;const token=++generation.current;try{const next=await getTripUpdates(tripId);if(token===generation.current&&identity.current===tripId){setData(next);setError('')}}catch(e){if(token===generation.current&&identity.current===tripId){setData(null);setExpanded(null);setError(e instanceof Error?e.message:'暂时无法读取旅行更新')}}},[tripId]);
 useEffect(()=>{setData(null);setExpanded(null);setConfirm(false);setBusy(false);void load();void checkTripUpdates(tripId).then(()=>load()).catch(()=>{});return()=>{generation.current++}},[tripId,tripVersion,load]);
 useEffect(()=>{if(!data)return;const pending=data.check_status==='checking'||data.items.some(item=>item.status==='planning');if(!pending)return;const timer=window.setInterval(()=>void load(),4000);return()=>window.clearInterval(timer)},[data,load]);
 async function action(item:TripUpdate,which:'preview'|'accept'|'dismiss'|'undo'){
  if(busy)return;setBusy(true);setError('');const id=tripId;
  try{await decideTripUpdate(id,item,which,tripVersion);if(identity.current!==id)return;await load();if(which==='accept'||which==='undo')await onChanged()}
  catch(e){if(identity.current===id)setError(e instanceof Error?e.message:'操作暂未完成')}finally{if(identity.current===id)setBusy(false)}
 }
 async function policy(value:TripUpdatesData['policy']){if(!data||busy)return;setBusy(true);setError('');const id=tripId;try{await setTripUpdatePolicy(id,tripVersion,data.policy_version,value,confirm);if(identity.current!==id)return;setConfirm(false);await load()}catch(e){if(identity.current===id)setError(e instanceof Error?e.message:'授权暂未保存')}finally{if(identity.current===id)setBusy(false)}}
 async function recheck(){setBusy(true);setError('');const id=tripId;try{const result=await checkTripUpdates(id,true);if(identity.current!==id)return;await load();if(result.status==='not_due')setError('请在上次检查满5分钟后再核实；已有检查正在进行时请等待完成。正式安排保持原样。')}catch(e){if(identity.current===id)setError(e instanceof Error?e.message:'暂时无法核实天气')}finally{if(identity.current===id)setBusy(false)}}
 return <section className="trip-updates" aria-label="旅行更新">
  <header><div><h3>旅行更新</h3><p>天气与已保存偏好的影响，都在这里查看和决定。</p></div><button type="button" disabled={busy} onClick={()=>void load()}>{error?'重试读取':'刷新'}</button></header>
  {error&&<p role="alert" className="trip-updates-error">{error}</p>}
  {!data&&!error&&<p role="status">正在读取更新…</p>}
  {data&&<><p className="trip-updates-status">{data.check_message||'打开旅行时会补查超过六小时未更新的天气，仅覆盖未来七天及供应商实际预报范围。'}</p>
   {data.check_status==='unavailable'&&<p>本次未能完成天气检查。可在上次检查满5分钟后重试，自动检查仍按六小时周期进行。<button type="button" disabled={busy} onClick={()=>void recheck()}>重新核实天气</button></p>}
   <details><summary>调整方式：{data.policy==='suggest'?'先给建议，由我采用':'已授权此旅行的低风险自动调整'}</summary>
    <p>默认只建议。授权后，只允许调整未来、尚未开始、未锁定且无预约的同日活动顺序，或在你已认可的备选间替换。城市、日期、住宿、必去项目、预约和预算上限均受保护。费用、开放时间或约束无法核实时仍由你决定。</p>
    <p>目前可自动核实的开放公告仅覆盖少数场馆与公告日期。只有保持原地点和费用、全程使用已核实步行路段且有对应开放证据的同日排序，才可能自动采用；其他地点和新增费用的替换会继续保留人工确认。</p>
    {data.policy==='suggest'?<><label className="trip-updates-consent"><input type="checkbox" checked={confirm} onChange={e=>setConfirm(e.target.checked)}/>我确认仅对这趟旅行授权上述范围</label><button type="button" disabled={!confirm||busy} onClick={()=>void policy('low_risk_auto')}>开启此旅行的低风险自动调整</button></>:<button type="button" disabled={busy} onClick={()=>void policy('suggest')}>关闭自动调整，恢复只给建议</button>}
   </details>
   {!data.items.length&&<p>暂无需要你处理的更新。已保存的安排保持原样。</p>}
   <div className="trip-updates-list">{data.items.map(item=>{const stale=item.base_trip_version!==tripVersion&&item.status!=='accepted';const expired=!!item.evidence_expires_at&&Date.parse(item.evidence_expires_at)<=Date.now();const done=['accepted','dismissed','undone'].includes(item.status);return <article key={item.id}>
    <div className="trip-updates-label"><strong>{item.kind==='weather'?'天气影响':'偏好影响'}</strong><span>{item.status==='accepted'&&item.authorization.policy==='low_risk_auto'?'已按此旅行授权自动采用':states[item.status]||'待查看'}</span></div><p>{item.reason}</p>
    <ul>{item.affected.map(a=><li key={a.id}>{a.date} {a.scheduled_time.slice(0,5)} · {a.name}</li>)}</ul>
    {item.preference_changes&&<p>变更项目：{Object.keys(item.preference_changes).map(k=>k==='interests'?'长期兴趣':'偏好类别').join('、')}。仅明确保存的偏好参与比较。</p>}
    {!!item.auto_blockers.length&&<ul className="trip-updates-status">{item.auto_blockers.map(text=><li key={text}>{text}</li>)}</ul>}
    {stale&&!done&&<p>旅行已有后续修改，此建议需要重新检查。</p>}{expired&&!done&&<p>天气依据已过期，本建议不能直接采用。<button type="button" disabled={busy} onClick={()=>void recheck()}>重新核实天气</button></p>}
    {item.review&&<><button type="button" onClick={()=>setExpanded(expanded===item.id?null:item.id)}>{expanded===item.id?'收起前后对照':'查看替代与前后差异'}</button>{expanded===item.id&&<div className="trip-updates-diff">{item.review.changes.map((change,index)=><div key={index}><p><b>原安排</b> {stop(change.before)}</p><p><b>建议安排</b> {stop(change.after)}</p></div>)}{item.review.warnings.map((w,index)=><p key={index}>{w.message||'这份建议有待核实事项，请确认后再采用。'}</p>)}{!item.review.complete&&<p>对照信息不完整，暂不能采用。</p>}</div>}</>}
    <div className="trip-updates-actions">{!done&&<>
      {!item.review&&item.status!=='planning'&&<button type="button" disabled={busy||stale||expired} onClick={()=>void action(item,'preview')}>生成修改预览</button>}
      {item.review?.complete&&item.status==='ready'&&<button type="button" disabled={busy||stale||expired||expanded!==item.id} onClick={()=>void action(item,'accept')}>采用这份调整</button>}
      <button type="button" disabled={busy} onClick={()=>void action(item,'dismiss')}>保留原案</button>
     </>}{item.status==='accepted'&&<button type="button" disabled={busy||item.accepted_trip_version!==tripVersion} onClick={()=>void action(item,'undo')}>撤销这项调整</button>}</div>
    {item.status==='accepted'&&item.accepted_trip_version!==tripVersion&&<p>采用后已有后续修改，不能用撤销覆盖它。</p>}
   </article>})}</div></>}
 </section>
}
