import {Link} from 'react-router-dom';
import type {CandidatePresentation} from '../domain/types';
import {approvedPhotos} from '../data/placeContentRepository';
import {PlaceCover} from '../components/PlacePhotos';
import {clock} from './arrangementApi';
import './ConversationCandidate.css';

const stageLabels: Record<CandidatePresentation['stage'], string> = {
  ready:'当前候选 · 待保存',needs_input:'待补充',saving:'正在保存',saved:'已保存',needs_review:'待更新',stale:'待更新',failed:'未完成',
};
const routeProviderLabel = (provider: string) => ['amap','amap route 2.0','高德','高德地图'].includes(provider.trim().toLowerCase()) ? '高德' : '地图';
function timeRange(start: string | null, end: string | null) {
  return start && end ? `${clock(start)}—${clock(end)}` : start ? `${clock(start)}开始，结束时间待定` : end ? `${clock(end)}结束，开始时间待定` : '时间待定';
}
export function ConversationCandidate({candidate:c,busy,saving=false,invalidated=false,onSave,onContinue}: {candidate:CandidatePresentation;busy:boolean;saving?:boolean;invalidated?:boolean;onSave:()=>void;onContinue:()=>void}) {
  const stage=saving?"saving":invalidated&&c.stage==='ready'?"needs_review":c.stage==='ready'&&c.blockers.length?'needs_input':c.stage;
  const blocker=c.blockers[0]?.split(/[。！？]/,1)[0].trim();
  const blockingHint=blocker ? `${blocker}。请继续调整。`
    : stage==='failed' ? '请重新发送要求，继续准备这份候选。'
    : stage==='stale'||stage==='needs_review'||stage==='needs_input' ? '请继续调整，更新这份候选。' : '';
  const modes:Record<string,string>={walk:'步行',driving:'驾车',transit:'公交'};
  const names=new Map(c.stops.map(s=>[s.ref,s.name]));
  const rows=[...c.stops.map(s=>({...s,label:s.name,kind:'visit'})),...c.windows].sort((a,b)=>a.day_date.localeCompare(b.day_date)||(a.start_time??'').localeCompare(b.start_time??''));
  return <section className="conversation-candidate" aria-label="对话中的行程候选">
    <p className="conversation-candidate-stage" role="status">{stageLabels[stage]}</p>
    <h2>{c.title}</h2><p className="conversation-candidate-dates">{c.city} · {c.start_date}—{c.end_date}</p>
    <div className="conversation-candidate-actions">
      {stage==='ready'&&<button className="conversation-candidate-save" disabled={busy||c.blockers.length>0} onClick={onSave}>保存到我的安排</button>}
      {stage!=='saved'&&<button disabled={busy||stage==='saving'} onClick={onContinue}>继续调整</button>}
      {stage==='saved'&&c.trip_id&&<Link to={`/trips/${c.trip_id}`}>查看我的安排</Link>}
    </div>
    {c.change_summary.length>0&&<div className="conversation-candidate-changes" aria-label="这次调整">{c.change_summary.map((text,i)=><p key={i}>{text}</p>)}</div>}
    <div className="conversation-candidate-days">{[...new Set(rows.map(row=>row.day_date))].map((day,index)=><section key={day} aria-label={`第${index+1}天候选`}>
      <h4>第{index+1}天 · {day}</h4><div className="conversation-candidate-stops">{rows.filter(row=>row.day_date===day).map(row=>{
        const stop=c.stops.find(item=>item.ref===row.ref);
        if(!stop)return <p className="conversation-candidate-window" key={row.ref}>{row.label} · {timeRange(row.start_time,row.end_time)}</p>;
        const photos=stop.place_ref?approvedPhotos(stop.images,stop.place_ref.place_id,stop.place_ref.external_ref.provider_place_id):[];
        return <article key={stop.ref}>{photos.length>0&&<PlaceCover photos={photos}/>}<h3>{stop.name}</h3><p>{clock(stop.start_time)}—{clock(stop.end_time)} · 停留{stop.duration_minutes}分钟</p>{stop.address&&<p>{stop.address}</p>}{stop.note&&<p className="conversation-candidate-note">{stop.note}</p>}
          {c.routes.filter(route=>route.from_ref===stop.ref).map((r,i)=><p className="conversation-candidate-route" key={i}>{names.get(r.from_ref)||'起点待核对'} → {names.get(r.to_ref)||'终点待核对'} · {modes[r.mode]??'交通方式待确认'} · 约{r.duration_minutes}分钟 · {r.distance_meters}米 · {routeProviderLabel(r.provider)}路线估计</p>)}
        </article>;
      })}</div></section>)}</div>
    {blockingHint&&<p className="conversation-candidate-blocker" role="alert">{blockingHint}</p>}

  </section>;
}
