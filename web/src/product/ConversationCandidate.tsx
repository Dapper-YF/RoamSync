import {Fragment,useEffect,useState,useRef,type ReactNode} from 'react';
import {Link} from 'react-router-dom';
import type {CandidatePresentation} from '../domain/types';
import {approvedPhotos} from '../data/placeContentRepository';
import {PlaceCover} from '../components/PlacePhotos';
import {clock} from './arrangementApi';
import './ConversationCandidate.css';

const stageLabels: Record<CandidatePresentation['stage'], string> = {
  ready:'行程预览',needs_input:'还需要补充信息',saving:'正在保存到我的安排',saved:'已保存到我的安排',needs_review:'需要重新核对',stale:'请重新核对这份安排',failed:'暂时没能准备好行程',
};
const routeProviderLabel = (provider: string) => ['amap','amap route 2.0','高德','高德地图'].includes(provider.trim().toLowerCase()) ? '高德' : '地图';
function timeRange(start: string | null, end: string | null) {
  return start && end ? `${clock(start)}—${clock(end)}` : start ? `${clock(start)}开始，结束时间待定` : end ? `${clock(end)}结束，开始时间待定` : '时间待定';
}
function OptionalDetails({item}: {item:CandidatePresentation['windows'][number]}) {
  return <div className="candidate-optional-intent">
    <span>备选 · 未排入日程，不计入已排程费用</span>
    {(item.start_time||item.duration_minutes)&&<p>意向时间 {timeRange(item.start_time,item.end_time)}{item.duration_minutes!=null?` · 停留${item.duration_minutes}分钟`:''}；仍需另行安排</p>}
    {item.place_ref&&<p>地点身份已核实 · {item.address||'地址待核对'}</p>}
    {item.note&&<p>{item.note}</p>}
    {item.suggested_duration_minutes!=null&&<p>参考停留{item.suggested_duration_minutes}分钟{item.duration_is_default?'（规划建议）':''}</p>}
    {item.estimated_cost_fen!=null&&<p>备选费用参考 ¥{(item.estimated_cost_fen/100).toFixed(2)} · {item.cost_nature==='provider_reference'?'地图参考价':'规划估计'}</p>}
  </div>;
}

export type CandidateStopRenderer = (stop: CandidatePresentation["stops"][number], timing: string) => ReactNode;

export function ConversationCandidate({candidate:c,busy,saving=false,invalidated=false,inline=false,replyText="",renderStop,onSave,onContinue,onRefresh}: {candidate:CandidatePresentation;busy:boolean;saving?:boolean;invalidated?:boolean;inline?:boolean;replyText?:string;renderStop?:CandidateStopRenderer;onSave:()=>void;onContinue:()=>void;onRefresh?:()=>void}) {
  const [details,setDetails]=useState(false);
  const fullDialog=useRef<HTMLDialogElement>(null);
  const openButton=useRef<HTMLButtonElement>(null);
  function closeDetails(){
    setDetails(false);
    requestAnimationFrame(()=>openButton.current?.focus());
  }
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
  const rows=[...c.stops.map(s=>({...s,label:s.name,kind:'visit'})),...c.windows].sort((a,b)=>a.day_date.localeCompare(b.day_date)||(a.start_time??'99:99').localeCompare(b.start_time??'99:99'));
  const dates=[...new Set([...rows.map(row=>row.day_date), ...(c.day_constraints?.map(day=>day.day_date) ?? [])])].sort();
  const changeSummary=c.change_summary.length>0&&<div className="conversation-candidate-changes" aria-label="这次调整">
    <strong>这次改了什么</strong>
    {c.change_summary.map((text,i)=><p key={i}>{text}</p>)}
  </div>;
  const decisions=<>
    {stage!=='saved'&&<button className="conversation-candidate-save" disabled={busy||stage!=='ready'} onClick={()=>{if(details)closeDetails();onSave()}}>保存这份行程</button>}
    {stage!=='saved'&&onRefresh&&(expired||stage==='needs_review'||stage==='stale')&&<button disabled={busy} onClick={()=>{if(details)closeDetails();onRefresh()}}>重新核对</button>}
    {stage!=='saved'&&<button disabled={busy||stage==='saving'} onClick={()=>{if(details)closeDetails();onContinue()}}>继续调整</button>}
    {stage==='saved'&&c.trip_id&&<Link to={`/trips/${c.trip_id}`}>查看我的安排</Link>}
  </>;
  const status = <>
    {statusReason&&!(expired&&statusReason.includes('过有效期'))&&<p role="alert">{statusReason}</p>}
    {expired&&stage!=='saved'&&<p role="alert">路线资料已过有效期，内容仍保留。{onRefresh?'请点「重新核对」，更新地点与路线后再确认。':'请让助手重新核对地点与路线后再确认。'}</p>}
    {blockingHint&&<p className="conversation-candidate-blocker" role="alert">{blocker?<><span>{blocker}</span>。请继续调整。</>:blockingHint}</p>}
  </>;
  if (inline) {
    const placeRows = new Map(c.stops.map(stop => [stop.ref, renderStop?.(stop, timeRange(stop.start_time, stop.end_time))]));
    return <div className="conversation-candidate-inline" role="group" aria-label="当前行程与确认">
      {stage !== "ready" && !statusReason && !blockingHint && !expired && <p role="status">{stageLabels[stage]}</p>}
      {!dates.length && c.summary && !replyText.includes(c.summary) && <p>{c.summary}</p>}
      {dates.map((date, index) => {
        const day = c.day_constraints?.find(item => item.day_date === date);
        const planned = rows.filter(row => row.day_date === date && row.kind !== "optional");
        const optional = c.windows.filter(row => row.day_date === date && row.kind === "optional");
        const editorial = planned.some(row => placeRows.get(row.ref));
        return <div key={date} className={editorial ? "assistant-place-day" : undefined}>
          {editorial ? <>
            <p className="assistant-place-day-heading">第 {day?.day_index ?? index + 1} 天 · <time dateTime={date}>{date.slice(5).replace("-", " 月 ")} 日</time></p>
            {day && <p className="assistant-place-day-note">{clock(day.start_time)}—{clock(day.end_time)} · {modes[day.transport_mode] || "交通方式待确认"}</p>}
            {planned.map(row => <Fragment key={row.ref}>{placeRows.get(row.ref) ??
              <p className="assistant-place-day-note">{row.label}{(row.start_time || row.end_time) && `（${timeRange(row.start_time, row.end_time)}）`}</p>}
            </Fragment>)}
            {!!optional.length && <p className="assistant-place-day-note">备选（未排入日程）{optional.map(row => row.label).join("、")}</p>}
          </> : <p>
            第 {day?.day_index ?? index + 1} 天（{date}），
            {planned.length ? <>安排{planned.map((row, rowIndex) => <span key={row.ref}>
              {rowIndex > 0 && "、"}<span>{row.label}</span>{(row.start_time || row.end_time) && `（${timeRange(row.start_time, row.end_time)}）`}
            </span>)}。</> : "无固定安排。"}
            {day && `这天可用时间为 ${clock(day.start_time)}—${clock(day.end_time)}，${modes[day.transport_mode] ? "按" + modes[day.transport_mode] + "安排交通" : "交通方式待确认"}。`}
            {!!optional.length && <>可另选{optional.map(row => row.label).join("、")}，这些备选未排入日程。</>}
          </p>}
        </div>;
      })}
      {status}
      <div className="assistant-inline-actions">{decisions}</div>
    </div>;
  }
  return <section className="conversation-candidate" aria-label="对话中的行程候选">
    <p className="conversation-candidate-stage" role="status">{stageLabels[stage]}</p>
    <h2>{c.title}</h2><p className="conversation-candidate-dates">{c.city} · {c.start_date}—{c.end_date}</p>
    {!details&&changeSummary}
    <div className="conversation-candidate-actions">
      {!details&&decisions}
      <button ref={openButton} aria-haspopup="dialog" aria-expanded={details} onClick={()=>setDetails(true)}>查看完整行程</button>
    </div>
    {!details&&status}

    {c.summary&&<details className="conversation-candidate-details"><summary>安排说明</summary><p>{c.summary}</p></details>}
    {details&&<dialog ref={fullDialog} className="candidate-full-dialog" aria-label="完整行程" onCancel={closeDetails} onKeyDown={event=>{if(event.key==="Escape")event.stopPropagation();}}>
      <button className="candidate-dialog-close" onClick={closeDetails} aria-label="关闭完整行程">关闭 ×</button>
      <div className="conversation-candidate-details">
        <p className="conversation-candidate-stage">{stageLabels[stage]}</p>
        <h2>{c.title}</h2>
        {changeSummary}
        {stage!=='ready'&&stage!=='saved'&&stage!=='saving'&&(statusReason||blockingHint||expired)&&
          <p className="conversation-candidate-blocker" role="alert">{expired?'路线资料已过期，请重新核对。':statusReason||blockingHint}</p>}
        <ol aria-label="完整行程时间轴" className="candidate-full-days">{dates.map((day,index)=>{
          const bounds=c.day_constraints?.find(value=>value.day_date===day);
          const mode=bounds?.transport_mode??c.constraints?.transport_mode;
          return <li key={day} className="candidate-full-day">
            <h3>第 {bounds?.day_index??index+1} 天 <span>{day.slice(5)}</span></h3>
            {bounds&&<p>{clock(bounds.start_time)}—{clock(bounds.end_time)} · {modes[bounds.transport_mode]??'交通待确认'}</p>}
            {!bounds&&mode&&<p>{modes[mode]??'交通待确认'}</p>}
            <ul>{rows.filter(row=>row.day_date===day).map(row=>{
              const stop=c.stops.find(item=>item.ref===row.ref);
              return <li key={row.ref}>
                <time>{row.kind==='optional'?'备选':timeRange(row.start_time,row.end_time)}</time>
                <strong>{row.label}</strong>
                {stop&&<span>停留{stop.duration_minutes}分钟{stop.address&&` · ${stop.address}`}</span>}
                {row.kind==='optional'&&<OptionalDetails item={row}/>}
                {!stop&&row.kind!=='optional'&&windowLabels[row.kind]&&row.label!==windowLabels[row.kind]&&<span>{windowLabels[row.kind]}</span>}
                {stop&&<details><summary>地点与路线</summary>
                  {!stop.address&&<p>地址待核对</p>}
                  {stop.note&&<p>{stop.note}</p>}
                  {c.routes.filter(route=>route.from_ref===stop.ref).map((route,i)=><p key={i}>
                    前往 {names.get(route.to_ref)||'下一站'} · {modes[route.mode]||'交通方式待确认'}约{route.duration_minutes}分钟 · {route.distance_meters}米 · {routeProviderLabel(route.provider)}路线估计
                  </p>)}
                </details>}
              </li>;
            })}</ul>
          </li>;
        })}</ol>
      {(c.constraints||c.day_constraints?.length||c.constraint_checks?.length||c.stops.some(s=>s.estimated_cost_fen!=null))&&<details className="candidate-full-facts" aria-label="预算与安排细节">
        <summary>预算与安排细节</summary>
        {c.constraints&&<>
          <p>默认可用时间 {clock(c.constraints.daily_start_time)}—{clock(c.constraints.daily_end_time)}</p>
          <p>默认交通方式 {modes[c.constraints.transport_mode]??'待确认'}</p>
          {c.constraints.total_budget_fen!=null&&<p>总预算 {money(c.constraints.total_budget_fen)}</p>}
          {c.constraints.daily_budget_fen!=null&&<p>每日预算 {money(c.constraints.daily_budget_fen)}</p>}
          {c.constraints.max_walking_minutes!=null&&<p>步行上限 {c.constraints.max_walking_minutes}分钟 · {({inter_activity:'仅活动间交通',inter_activity_travel_only:'仅活动间交通',all_day:'全天步行',continuous:'连续步行'} as Record<string,string>)[c.constraints.walking_scope]??'适用范围待确认'}</p>}
        </>}
        {c.day_constraints?.map(day=><p key={day.day_index}>第{day.day_index}天 · {day.day_date} · {clock(day.start_time)}—{clock(day.end_time)} · {modes[day.transport_mode]??'交通待确认'}</p>)}
        {c.stops.filter(s=>s.estimated_cost_fen!=null).map(s=><p key={s.ref}>{s.name} · {money(s.estimated_cost_fen!)} · {s.cost_nature==='provider_reference'?'地图参考价':'规划估计'}</p>)}
        {c.stops.some(s=>s.estimated_cost_fen!=null)&&<p>费用不是真实报价，实际门票、餐饮和现场支出仍需核对。</p>}
        {c.constraint_checks?.map((check,i)=><p key={i}>{check.source_quote.trim()||`第${i+1}项已记录要求（原话暂不可读，请核对）`} · {({satisfied:'已满足',violated:'未满足',unverified:'尚未核实'} as const)[check.status]}</p>)}
      </details>}
      </div>
      <div className="conversation-candidate-actions candidate-full-actions">{decisions}</div>
    </dialog>}
    {!details&&<div className="conversation-candidate-days">{dates.map((day,index)=><section key={day} aria-label={`第${index+1}天候选`}>
      <h4>第{index+1}天 · {day.slice(5)}</h4>{c.day_constraints?.filter(bound=>bound.day_date===day).map(bound=><p key={bound.day_index}>可用时间 {clock(bound.start_time)}—{clock(bound.end_time)} · {modes[bound.transport_mode]??'交通待确认'}</p>)}<div className="conversation-candidate-stops">{rows.filter(row=>row.day_date===day).map(row=>{
        const stop=c.stops.find(item=>item.ref===row.ref);
        if(!stop)return <div className="conversation-candidate-window" key={row.ref}>{row.label}{row.kind==='optional'?<OptionalDetails item={row}/>:<p>{timeRange(row.start_time,row.end_time)}</p>}</div>;
        const photos=stop.place_ref?approvedPhotos(stop.images,stop.place_ref.place_id,stop.place_ref.external_ref.provider_place_id):[];
        return <article key={stop.ref}>{photos.length>0&&<PlaceCover photos={photos}/>}<h3>{stop.name}</h3><p>{clock(stop.start_time)}—{clock(stop.end_time)} · 停留{stop.duration_minutes}分钟</p>{stop.address&&<p>{stop.address}</p>}{stop.note&&<p className="conversation-candidate-note">{stop.note}</p>}
          {c.routes.filter(route=>route.from_ref===stop.ref).map((r,i)=><p className="conversation-candidate-route" key={i}>{names.get(r.from_ref)||'起点待核对'} → {names.get(r.to_ref)||'终点待核对'} · {modes[r.mode]??'交通方式待确认'} · 约{r.duration_minutes}分钟 · {r.distance_meters}米 · {routeProviderLabel(r.provider)}路线估计</p>)}
        </article>;
      })}</div></section>)}</div>}
  </section>;
}
