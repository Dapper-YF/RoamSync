import {useEffect,useState,useRef} from 'react';
import {Link} from 'react-router-dom';
import type {CandidatePresentation} from '../domain/types';
import {approvedPhotos} from '../data/placeContentRepository';
import {PlaceCover} from '../components/PlacePhotos';
import {clock} from './arrangementApi';
import './ConversationCandidate.css';

const stageLabels: Record<CandidatePresentation['stage'], string> = {
  ready:'当前候选 · 待保存',needs_input:'还需要补充信息',saving:'正在保存到我的安排',saved:'已保存到我的安排',needs_review:'需要重新核对',stale:'候选已过期',failed:'候选准备失败',
};
const routeProviderLabel = (provider: string) => ['amap','amap route 2.0','高德','高德地图'].includes(provider.trim().toLowerCase()) ? '高德' : '地图';
function timeRange(start: string | null, end: string | null) {
  return start && end ? `${clock(start)}—${clock(end)}` : start ? `${clock(start)}开始，结束时间待定` : end ? `${clock(end)}结束，开始时间待定` : '时间待定';
}
export function ConversationCandidate({candidate:c,busy,saving=false,invalidated=false,onSave,onContinue,onRefresh}: {candidate:CandidatePresentation;busy:boolean;saving?:boolean;invalidated?:boolean;onSave:()=>void;onContinue:()=>void;onRefresh?:()=>void}) {
  const [details,setDetails]=useState(false);
  const fullDialog=useRef<HTMLDialogElement>(null);
  useEffect(()=>{if(details&&fullDialog.current){if(fullDialog.current.showModal)fullDialog.current.showModal();else fullDialog.current.setAttribute("open","");}},[details]);
  const [now,setNow]=useState(Date.now);
  useEffect(()=>{
    const deadline=Date.parse(c.evidence_expires_at??'');
    if(!Number.isFinite(deadline))return;
    const timer=setTimeout(()=>setNow(Date.now()),Math.max(0,deadline-Date.now())+20);
    return ()=>clearTimeout(timer);
  },[c.evidence_expires_at]);
  const expired=!!c.evidence_expires_at&&Date.parse(c.evidence_expires_at)<=now;

  const money=(fen:number)=>`¥${Number((fen/100).toFixed(2))}`;
  const windowLabels:Record<string,string>={meal:'用餐时间',rest:'休息时间',free_window:'自由时间',optional:'备选安排',blank_day:'整天留空'};
  const stage=saving?"saving":expired&&c.stage==='ready'?"needs_review":invalidated&&c.stage==='ready'?"needs_review":c.stage==='ready'&&c.blockers.length?'needs_input':c.stage;
  const blocker=c.blockers[0]?.split(/[。！？]/,1)[0].trim();
  const statusReason=(c as CandidatePresentation & {status_reason?:string}).status_reason;
  const blockingHint=blocker ? `${blocker}。请继续调整。`
    : expired ? ''
    : stage==='failed' ? '请重新发送要求，继续准备这份候选。'
    : stage==='stale'||stage==='needs_review'||stage==='needs_input' ? '请继续调整，更新这份候选。' : '';
  const modes:Record<string,string>={walk:'步行',driving:'驾车',transit:'公交'};
  const names=new Map(c.stops.map(s=>[s.ref,s.name]));
  const rows=[...c.stops.map(s=>({...s,label:s.name,kind:'visit'})),...c.windows].sort((a,b)=>a.day_date.localeCompare(b.day_date)||(a.start_time??'').localeCompare(b.start_time??''));
  return <section className="conversation-candidate" aria-label="对话中的行程候选">
    <p className="conversation-candidate-stage" role="status">{stageLabels[stage]}</p>
    <h2>{c.title}</h2><p className="conversation-candidate-version" aria-label="候选版本">候选版本 v{c.draft_version}</p><p className="conversation-candidate-dates">{c.city} · {c.start_date}—{c.end_date}</p>
    <div className="conversation-candidate-actions">
      {stage!=='saved'&&<button className="conversation-candidate-save" disabled={busy||stage!=='ready'} onClick={onSave}>确认行程</button>}
      {stage!=='saved' && onRefresh && (expired||stage==='needs_review'||stage==='stale') && <button disabled={busy} onClick={onRefresh}>重新核对</button>}
      {stage!=='saved'&&<button disabled={busy||stage==='saving'} onClick={onContinue}>继续调整</button>}
      <button aria-expanded={details} onClick={()=>setDetails(v=>!v)}>{details?'收起完整候选':'查看完整候选'}</button>
      {stage==='saved'&&c.trip_id&&<Link to={`/trips/${c.trip_id}`}>查看我的安排</Link>}
    </div>
    {statusReason&&!(expired&&statusReason.includes('过有效期'))&&<p role="alert">{statusReason}</p>}
    {expired&&stage!=='saved'&&<p role="alert">路线资料已过有效期，内容仍保留。{onRefresh?'请点「重新核对」，更新地点与路线后再确认。':'请让助手重新核对地点与路线后再确认。'}</p>}
    {stage==='ready'&&<p className="candidate-confirm-hint">点击确认，或在对话中说「就按这份行程定了」，都会保存到我的安排。</p>}
    {blockingHint&&<p className="conversation-candidate-blocker" role="alert">{blocker?<><span>{blocker}</span>。请继续调整。</>:blockingHint}</p>}

    {c.summary&&<details className="conversation-candidate-details"><summary>安排说明</summary><p>{c.summary}</p></details>}
    {details&&<dialog ref={fullDialog} className="candidate-full-dialog" aria-label="完整候选" onCancel={()=>setDetails(false)} onKeyDown={event=>{if(event.key==="Escape")event.stopPropagation();}}><button className="candidate-dialog-close" onClick={()=>setDetails(false)} aria-label="关闭完整候选">关闭 ×</button><div className="conversation-candidate-details"><h3>完整候选 · 日程与费用</h3><p>日程预览 · {stage==='saved'?'已保存':'尚未保存'}</p><ol aria-label="完整候选时间轴">{rows.map(row=>{const stop=c.stops.find(item=>item.ref===row.ref);return <li key={row.ref}><time>{row.day_date} {timeRange(row.start_time,row.end_time)}</time><strong>{row.label}</strong>{stop?<><span>停留{stop.duration_minutes}分钟 · {stop.address||'地址待核对'}</span>{stop.note&&<p>{stop.note}</p>}</>:<span>{windowLabels[row.kind]||'安排类别待核对'}</span>}{stop&&c.routes.filter(r=>r.from_ref===stop.ref).map((r,i)=><p className="conversation-candidate-route" key={i}>{names.get(r.from_ref)||"起点待核对"} → {names.get(r.to_ref)||"终点待核对"} · {modes[r.mode]||"交通方式待确认"} · 约{r.duration_minutes}分钟 · {r.distance_meters}米 · {routeProviderLabel(r.provider)}路线估计</p>)}</li>})}</ol>
      {(c.constraints||c.constraint_checks?.length||c.stops.some(s=>s.estimated_cost_fen!=null))&&<section aria-label="候选条件与费用">
        <h3>条件与费用</h3>
        {c.constraints&&<>
          <p>每日可用时间 {clock(c.constraints.daily_start_time)}—{clock(c.constraints.daily_end_time)}</p>
          <p>交通方式 {modes[c.constraints.transport_mode]??'待确认'}</p>
          {c.constraints.total_budget_fen!=null&&<p>总预算 {money(c.constraints.total_budget_fen)}</p>}
          {c.constraints.daily_budget_fen!=null&&<p>每日预算 {money(c.constraints.daily_budget_fen)}</p>}
          {c.constraints.max_walking_minutes!=null&&<p>步行上限 {c.constraints.max_walking_minutes}分钟 · {({inter_activity:'仅活动间交通',inter_activity_travel_only:'仅活动间交通',all_day:'全天步行',continuous:'连续步行'} as Record<string,string>)[c.constraints.walking_scope]??'适用范围待确认'}</p>}
        </>}
        {c.stops.filter(s=>s.estimated_cost_fen!=null).map(s=><p key={s.ref}>{s.name} · {money(s.estimated_cost_fen!)} · {s.cost_nature==='provider_reference'?'地图参考价':'规划估计'}</p>)}
        {c.stops.some(s=>s.estimated_cost_fen!=null)&&<p>费用不是真实报价，实际门票、餐饮和现场支出仍需核对。</p>}
        {c.constraint_checks?.map((check,i)=><p key={i}>{check.source_quote.trim()||`第${i+1}项已记录要求（原话暂不可读，请核对）`} · {({satisfied:'已满足',violated:'未满足',unverified:'尚未核实'} as const)[check.status]}</p>)}
      </section>}
    </div></dialog>}
    {c.change_summary.length>0&&<div className="conversation-candidate-changes" aria-label="这次调整">{c.change_summary.map((text,i)=><p key={i}>{text}</p>)}</div>}
    {!details&&<div className="conversation-candidate-days">{[...new Set(rows.map(row=>row.day_date))].map((day,index)=><section key={day} aria-label={`第${index+1}天候选`}>
      <h4>第{index+1}天 · {day}</h4><div className="conversation-candidate-stops">{rows.filter(row=>row.day_date===day).map(row=>{
        const stop=c.stops.find(item=>item.ref===row.ref);
        if(!stop)return <p className="conversation-candidate-window" key={row.ref}>{row.kind==='optional'?'备选 · ':''}{row.label} · {row.kind==='optional'?'未排入景点日程':timeRange(row.start_time,row.end_time)}</p>;
        const photos=stop.place_ref?approvedPhotos(stop.images,stop.place_ref.place_id,stop.place_ref.external_ref.provider_place_id):[];
        return <article key={stop.ref}>{photos.length>0&&<PlaceCover photos={photos}/>}<h3>{stop.name}</h3><p>{clock(stop.start_time)}—{clock(stop.end_time)} · 停留{stop.duration_minutes}分钟</p>{stop.address&&<p>{stop.address}</p>}{stop.note&&<p className="conversation-candidate-note">{stop.note}</p>}
          {c.routes.filter(route=>route.from_ref===stop.ref).map((r,i)=><p className="conversation-candidate-route" key={i}>{names.get(r.from_ref)||'起点待核对'} → {names.get(r.to_ref)||'终点待核对'} · {modes[r.mode]??'交通方式待确认'} · 约{r.duration_minutes}分钟 · {r.distance_meters}米 · {routeProviderLabel(r.provider)}路线估计</p>)}
        </article>;
      })}</div></section>)}</div>}
  </section>;
}
