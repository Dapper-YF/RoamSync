import { createRequestId } from "../utils/createRequestId";
import {ChengduDemoGallery} from './ChengduDemoGallery';
import {Fragment,lazy,Suspense,useCallback,useEffect,useId,useMemo,useRef,useState,type ReactNode} from 'react';
import {Link,useLocation} from 'react-router-dom';
import {CalendarDays, Map, X} from 'lucide-react';
import type {Activity,DayPlan,Trip,PlanningRun,PlanRevision,PlaceCandidate,ExecutionProgress,TripExecutionAction} from '../domain/types';
import {MapCanvas} from '../components/MapCanvas';
import {AssistantComposer} from '../product/AssistantComposer';
import {useOptionalTravelAssistant} from '../product/TravelAssistant';
import {assistantRequest,type Choice} from '../product/arrangementApi';
import {defaultHandbookDay,handbookRows,validMapRows,reviewDays,stopEnd,type HandbookRow} from './handbookModel';
import {JourneyExplanation} from './JourneyExplanation';
import {localDate,tripPhase,type JourneyPageProps} from './journeyApi';
import {useJourneyScene} from './continuity';
import './handbook.css';
import {HandbookPhoto} from './HandbookPhotos';
import {ApiTripPlanningRepository} from '../data/apiTripPlanningRepository';
import {JourneyReview} from './JourneyReview';
import './JourneyReview.css';
import {TripUpdates} from './TripUpdates';
import {planningErrorMessage} from '../utils/planningMessages';
import {ItineraryDayTabs, ItineraryEvent} from './ItineraryTimeline';
import { TripCommunityLinks } from '../community/TripCommunityLinks';
const handbookMapPadding:[number,number,number,number]=[44,44,44,44];
const JourneyCityCover=lazy(()=>import('./JourneyCityCover'));
const travelModes = { walk: '步行', driving: '驾车', transit: '公交' };

type Props=Pick<JourneyPageProps,'onAskAssistant'>&{trip:Trip;days:DayPlan[];places:PlaceCandidate[];runs:PlanningRun[];revisions:PlanRevision[];selection:string;selectDay:(id:string)=>void;busy:boolean;error:string;notice:string;refresh:()=>Promise<void>;perform:(fn:()=>Promise<unknown>,success:string)=>Promise<void>;execution:ReactNode;progress:ExecutionProgress|null;executionAction:(a:TripExecutionAction,id?:string)=>void};
export function HandbookJourney({trip,days,places,runs,revisions,selection,selectDay,busy,error,notice,refresh,perform,execution,onAskAssistant,progress,executionAction}:Props){
 const assistant=useOptionalTravelAssistant();
 const location=useLocation();
 const [mapOpen,setMapOpen]=useState(false);
 const mapPanel=useRef<HTMLDivElement>(null);
 const mapId=useId();
 const composer=useRef<HTMLTextAreaElement>(null);
 const [message,setMessage]=useJourneyScene(`trip.${trip.id}.chat`,'');
 const [preview,setPreview]=useJourneyScene<string>(`trip.${trip.id}.preview`,'');
 const [selectedMap,setSelectedMap]=useState<string|null>(null);
 const [mapFocus,setMapFocus]=useState(0);
 const [items,setItems]=useState<Choice[]>([]);
 const [itemError,setItemError]=useState('');
 const [extension,setExtension]=useState(30);
 const historical=tripPhase(trip,localDate())==='history';
 const day=defaultHandbookDay(days,selection,localDate());
 const pending=revisions.find(r=>r.id===preview);
 const protectedIds=useMemo(()=>[...(progress?.execution.activities.filter(a=>['arrived','in_progress','completed','skipped'].includes(a.status)).map(a=>a.activityId)||[]),...(progress?.execution.currentActivityId?[progress.execution.currentActivityId]:[])],[progress]);
 const rows=useMemo(()=>day?handbookRows(day,items,pending,places,protectedIds):[],[day,items,pending,places,protectedIds]);
 const mapRows=useMemo(()=>validMapRows(rows),[rows]);
 const mapActivities=useMemo(()=>mapRows.flatMap(({activity})=>activity?[activity]:[]),[mapRows]);
 const mappedIds=new Set(mapActivities.map(activity=>activity.id));
 const mapLegs=useMemo(()=>pending?[]:(day?.routeLegs||[]).filter(leg=>!leg.isEstimated&&leg.path&&leg.path.length>1),[day,pending]);
 const activeMap=mapRows.find(r=>r.activity?.id===selectedMap);
 const selectMap=useCallback((id:string)=>{
   setSelectedMap(id);
   setMapFocus(current=>current+1);
 },[]);
 const apiItems=async()=>{try{const data=await assistantRequest<{items:Choice[]}>(`/trips/${trip.id}/arrangement-items`);setItems(data.items);setItemError('')}catch{setItemError('未排程事项暂时无法读取，已保存活动仍可查看。')}};
 useEffect(()=>{void apiItems()},[trip.id,trip.version,assistant?.arrangement?.version]);
 useEffect(()=>{if(preview&&!revisions.some(r=>r.id===preview))setPreview('')},[preview,revisions]);
 useEffect(()=>{const requested=(location.state as {reviewRevisionId?:string}|null)?.reviewRevisionId;const revision=revisions.find(r=>r.id===requested);if(revision)openReview(revision)},[location.key,revisions.map(r=>r.id).join(',')]);
 function openReview(revision:PlanRevision) {
   const affected=reviewDays(days,items,revision,places,protectedIds).find(value=>value.changes.length&&value.day);
   if(affected?.day)selectDay(affected.day.id);
   setPreview(revision.id);
   requestAnimationFrame(()=>document.getElementById('journey-review')?.scrollIntoView?.({block:'start'}));
 }
 function openMap(id: string | null = null) {
   if(id)selectMap(id);else setSelectedMap(null);
   setMapOpen(true);
   const reduce=window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
   requestAnimationFrame(()=>mapPanel.current?.scrollIntoView?.({block:'nearest',behavior:reduce?'instant':'smooth'}));
 }
 function sendMessage() {
   const prompt=message.trim();
   if(!prompt || busy || assistant?.busy || assistant?.loading || !onAskAssistant)return;
   onAskAssistant({tripId:trip.id,tripTitle:trip.title,city:trip.destination,selectedDayId:day?.id,
     selectedDayDate:day?.date,prompt,sendImmediately:true});
   setMessage('');
 }
 const candidateDates=pending?.planningGoals?.targetDays.length?pending.planningGoals.targetDays:[...new Set(pending?.activities.map(a=>a.dayDate)||[])];
 const pendingBase=pending?runs.find(r=>r.id===pending.planningRunId)?.baseTripVersion:undefined;
 const stale=!!pending&&pendingBase!=null&&pendingBase!==trip.version;
 const unverified=!!pending&&(pendingBase==null||trip.version==null);
 const continueCandidate=()=>{
   const bound=days.find(d=>d.date===candidateDates[0]);
   if(bound)selectDay(bound.id);
   composer.current?.focus();
 };
 async function decide(r:PlanRevision,accept:boolean){await perform(()=>assistantRequest(`/plan-revisions/${r.id}/${accept?'accept':'reject'}`,{method:'POST'}),accept?'已采用调整并重新读取安排。':'已放弃建议。');void apiItems()}
 const stateNames={saved:'已保存',added:'新增 · 尚未采用',changed:'调整 · 尚未采用',removed:'移除 · 尚未采用',free:'有意留白',undated:'时间未定',optional:'备选 · 可以不去'};
 function executionActions(a:Activity){
  const p=progress;if(historical||!p||p.execution.status!=='in_progress'||p.execution.currentActivityId!==a.id||p.execution.currentDayPlanId!==day?.id)return null;
  const status=p.execution.activities.find(e=>e.activityId===a.id)?.status;
  const exp=p.currentActivityExperience;
  return <div className="handbook-actions" aria-label={`${a.name}的实际进度`}>{status==='pending'&&<><button disabled={busy} onClick={()=>executionAction('arrive',a.id)}>我已到达</button><button disabled={busy||a.canSkip===false} onClick={()=>executionAction('skip',a.id)}>跳过这站</button></>}{status==='arrived'&&<button disabled={busy} onClick={()=>executionAction('start_activity',a.id)}>开始体验</button>}{status==='in_progress'&&<><button disabled={busy} onClick={()=>executionAction('complete',a.id)}>完成这站</button>{exp?.activityId===a.id&&exp.activityExecutionId&&<><label>延长停留<select aria-label="延长停留分钟" disabled={busy} value={extension} onChange={e=>setExtension(Number(e.target.value))}>{[15,30,60,120,240,480].map(n=><option key={n} value={n}>{n}分钟</option>)}</select></label><button disabled={busy} onClick={()=>void perform(()=>new ApiTripPlanningRepository().extendStay(exp.activityExecutionId!,extension,createRequestId()),'已记录实际停留变化。')}>确认延长停留</button><button disabled={busy} onClick={()=>void perform(()=>new ApiTripPlanningRepository().leaveEarly(exp.activityExecutionId!,createRequestId()),'已记录提前离开。')}>提前离开</button></>}</>}</div>;
 }
 function renderRows(data: HandbookRow[], sourceDay: DayPlan) {
   const untimed = data.filter(row => row.state === 'undated' || row.state === 'optional');
   const scheduled = data.filter(row => row.state !== 'undated' && row.state !== 'optional');
   let previous: Activity | undefined;
   return (
     <>
       {!!scheduled.length && <ol className="itinerary-timeline" aria-label="当天时间轴">
         {scheduled.map(row => {
           const origin = previous;
           const activity = row.activity;
           if (activity) previous = activity;
           const leg = !pending && origin && activity ? sourceDay.routeLegs?.find(candidate =>
             candidate.fromActivityId === origin.id && candidate.toActivityId === activity.id,
           ) : undefined;
           const free = row.state === 'free';
           const start = /^\d{2}:\d{2}$/.test(row.time) ? row.time : undefined;
           const end = start ? free ? row.choice?.end?.slice(0, 5) : stopEnd(start, row.duration) || undefined : undefined;
           const status = pending && row.state === 'saved' ? '保持原样' : stateNames[row.state];
           return (
             <Fragment key={row.id}>
               {leg && <ItineraryEvent
                 kind={leg.mode}
                 compact
                 title={`前往 ${row.label} · ${travelModes[leg.mode]}约 ${leg.durationMinutes} 分钟${leg.isEstimated ? '（估算）' : ''}`}
                 duration={Number.isFinite(leg.distanceMeters) && leg.distanceMeters > 0
                   ? leg.distanceMeters < 1000 ? `${leg.distanceMeters} 米` : `${(leg.distanceMeters / 1000).toFixed(1)} 公里`
                   : undefined}
               />}
               <ItineraryEvent
                 title={row.label} start={start} end={end} status={row.state}
                 duration={row.duration != null ? `停留 ${row.duration} 分钟${activity?.scheduleLocked ? ' · 固定时间' : ''}` : !start ? (row.time || '时间待定') : undefined}
                 kind={free ? 'rest' : activity?.category || 'sight'}
               >
                 {pending && !free && <p className="handbook-status">{status}</p>}
                 {row.state === 'changed' && row.before && <p>原来 {row.before.scheduledTime.slice(0, 5)} · {row.before.durationMinutes}分钟</p>}
                 {activity && <HandbookPhoto city={trip.destination} name={activity.originalName || activity.name}
                   coordinates={activity.coordinates} placeRef={activity.canonicalPlaceRef} />}
                 {activity?.address && <p>{activity.address}</p>}
                 <JourneyExplanation texts={[row.reason, activity?.note]} />
                 {activity && mappedIds.has(activity.id) && <button className="handbook-stop-map" type="button"
                   aria-label={`在地图上查看${row.label}`} onClick={()=>openMap(activity.id)} />}
                 {!pending && activity && executionActions(activity)}
               </ItineraryEvent>
             </Fragment>
           );
         })}
       </ol>}
       {untimed.length > 0 && (
         <section className="handbook-unscheduled" aria-label="当天未排程事项">
           <h3>这天想去，时间未定</h3>
           <p>先留在这里，不自动填入时间轴。</p>
           <ul>{untimed.map(row => (
             <li key={row.id}>
               <strong>{row.label}</strong>
               <p>{row.state === 'optional' ? '备选，可以不去' : '已记下，尚未排程'}{row.time ? ` · ${row.time}` : ''}</p>
             </li>
           ))}</ul>
         </section>
       )}
     </>
   );
 }
 const dateLabel=(date:string)=>{const [year,month,day]=date.split('-');return Number(month)+' 月 '+Number(day)+' 日'+(year===trip.startDate.slice(0,4)?'':' '+year+' 年')};
 const title=trip.title===trip.destination+' · 旅行候选' ? trip.destination+'旅行' : trip.title;
 return <main className="journeys-page handbook structured-trip">
 <Link to="/trips" className="journeys-back">← 我的行程</Link>
 <header className="handbook-heading">
   <Suspense fallback={null}><JourneyCityCover city={trip.destination} hero /></Suspense>
   <div className="handbook-heading-copy">
     <h1>{title}</h1>
     <p className="handbook-date-line"><CalendarDays aria-hidden="true" size={16}/>
       <span>{dateLabel(trip.startDate)}{trip.endDate!==trip.startDate&&' — '+dateLabel(trip.endDate)}</span>
       {!!days.length&&<span>· {days.length} 天</span>}
     </p>
   </div>
 </header>
 {error&&<p role="alert">{error}<button onClick={()=>void refresh()}>重新读取</button></p>}
 {notice&&<p role="status">{notice}</p>}
 <section className="handbook-main structured-itinerary" aria-label="日程">
 <div className="handbook-section-heading"><h2>{pending?'调整预览':'行程'}</h2>
   {day&&<button className="handbook-map-toggle" type="button" aria-expanded={mapOpen} aria-controls={mapId}
     onClick={()=>mapOpen ? setMapOpen(false) : openMap()}>
     {mapOpen?<X aria-hidden="true" size={16}/>:<Map aria-hidden="true" size={16}/>} {mapOpen?'收起地图':'地图'}
   </button>}
 </div>
 <TripCommunityLinks trip={trip} day={day} />
 <ItineraryDayTabs active={day?.id}
   days={days.map((date, index) => ({ id: date.id, date: date.date, label: `第${index + 1}天` }))}
   onSelect={id => { selectDay(id); setSelectedMap(null); }}>
 {itemError&&<p role="alert">{itemError}<button onClick={()=>void apiItems()}>重试读取事项</button></p>}
 {pending&&<JourneyReview days={days} items={items} revision={pending} places={places} protectedIds={protectedIds} stale={stale} unverified={unverified} busy={busy}
   onDay={id=>{selectDay(id);setSelectedMap(null)}} onAccept={()=>void decide(pending,true)} onContinue={continueCandidate} onClose={()=>setPreview('')} onReject={()=>void decide(pending,false)}/>}
 {!pending&&revisions.length>0&&<div className="handbook-pending" aria-label="等你决定的调整">
   {revisions.map(r=><button key={r.id} onClick={()=>openReview(r)}>
     查看变化{r.planningGoals?.targetDays.length ? ' · '+r.planningGoals.targetDays.map(dateLabel).join('、') : ''}
   </button>)}
 </div>}
 <div id={mapId} ref={mapPanel} className="handbook-map-panel" hidden={!mapOpen}>
   {mapOpen&&(mapActivities.length ? <>
     <div className="handbook-map"><MapCanvas key={day?.id} center={trip.center} fitPadding={handbookMapPadding}
       activities={mapActivities} routeLegs={mapLegs} selectedActivityId={selectedMap} onSelectActivity={selectMap} zoomOnSelection focusRequest={mapFocus} /></div>
     {activeMap&&<p className="handbook-map-place"><strong>{activeMap.label}</strong> {activeMap.activity?.address||activeMap.time}</p>}
   </> : <p>这一天还没有可以在地图上显示的地点。</p>)}
 </div>
 {day?.theme && <h2 className="handbook-date-title">{day.theme}</h2>}
 {day && rows.length ? renderRows(rows, day) : <p className="handbook-empty">这一天还没有安排。</p>}
 </ItineraryDayTabs>
 {trip.version!=null&&!pending&&<TripUpdates tripId={trip.id} tripVersion={trip.version} onChanged={refresh} actionableOnly />}
 {!pending&&(tripPhase(trip,localDate())==='active'||['in_progress','paused','completed'].includes(progress?.execution.status||''))&&execution}
 {runs.filter(r=>['queued','researching','planning','validating'].includes(r.status)).map(r=><p role="status" key={r.id}>正在准备调整，已保存日程保持原样。</p>)}
 {runs.filter(r=>r.status==='awaiting_clarification').map(r=><section key={r.id}><h3>还需要补充一点</h3>{r.pendingInterrupt?.questions?.map(q=><p key={q}>{q}</p>)}</section>)}
 {runs[0]?.status==='failed'&&<p role="alert">最近一次调整未完成；已有日程与仍可用的候选会保留。{planningErrorMessage(runs[0].errorMessage,runs[0].errorCode)}</p>}
 {items.some(i=>!i.day_date&&!i.activity_id&&i.kind!=='cancelled')&&<section className="handbook-undated"><h2>还没定哪天</h2>{items.filter(i=>!i.day_date&&!i.activity_id&&i.kind!=='cancelled').map(i=><p key={i.id}>{i.label} · {i.time_period||''} · {i.kind==='optional'?'备选':'日期与时间未定'}</p>)}</section>}
 <ChengduDemoGallery tripId={trip.id}/>
 </section>
 {onAskAssistant&&<footer className="handbook-chat-dock" hidden={assistant?.isOpen}>
   <AssistantComposer inputRef={composer} draft={message} onChange={setMessage} onSubmit={sendMessage}
     disabled={busy||assistant?.busy||assistant?.loading} formLabel="行程聊天"
     placeholder="想聊聊这趟旅行，或改点什么？" />
 </footer>}
 </main>;
}
