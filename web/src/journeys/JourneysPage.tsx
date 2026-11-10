import {CHENGDU_DEMO_ID, ChengduDemoGallery} from './ChengduDemoGallery';
import { lazy, Suspense, useEffect, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ArrowRight, CalendarDays, Compass, FilePenLine, MapPin } from "lucide-react";
import { ApiTripPlanningRepository } from "../data/apiTripPlanningRepository";
import type { Draft } from "../data/draftRepository";
import type { Trip } from "../domain/types";
import { errorMessage, journeyDrafts, localDate, tripPhase } from "./journeyApi";
import { useJourneyScene } from "./continuity";
import "./journeys.css";
import './handbook.css';
import {handbookEnabled} from './handbookModel';
import {SavedIntentionsPanel} from './SavedIntentionsPanel';
import './TripManagement.css';

const JourneyCityCover = lazy(() => import("./JourneyCityCover"));

const tripsRepository = new ApiTripPlanningRepository();
// Reserved IDs owned exclusively by backend/app/demo_seed.py. Names, cities
// and ordinary UUIDs are never evidence that a user's trip is a demo.
const reservedDemoIds=new Set([1,2,3].map(n=>`00000000-0000-4000-8000-${String(n).padStart(12,'0')}`));
const groups = [["drafts", "正在筹划", "日期可以以后再定。先把想去的地方和旅行要求安排好。"], ["upcoming", "即将出发", "查看日程与出发前准备；待生成的旅行可以继续筹划。"], ["active", "正在旅行", "继续当前活动，查看下一站和实际进度。"], ["history", "过去与归档", "回看过去的日程，以及你已归档的安排。"]] as const;
export function JourneysPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [trips, setTrips] = useState<Trip[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [tab, setTab] = useJourneyScene<string>("tab", "upcoming");
  const [create, setCreate] = useJourneyScene("create", { city: "", title: "", requirements: "", days: 3 });
  const [busy, setBusy] = useState(false);
  const [browse, setBrowse] = useJourneyScene("browse", { query: "", limit: 12 });
  const isNew = location.pathname === "/drafts/new";
  async function load() {
    setLoading(true); setError("");
    const results = await Promise.allSettled([journeyDrafts.list(), tripsRepository.listTrips()]);
    if (results[0].status === "fulfilled") setDrafts(results[0].value);
    if (results[1].status === "fulfilled") setTrips(results[1].value.filter(trip=>!reservedDemoIds.has(trip.id)));
    const failures = results.filter(r => r.status === "rejected");
    if (failures.length) setError(failures.map(r => r.status === "rejected" ? errorMessage(r.reason) : "").join(" "));
    setLoading(false);
  }
  useEffect(() => { void load(); }, []);
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try { const draft = await journeyDrafts.create({ city: create.city.trim(), title: create.title.trim() || `${create.city.trim()}旅行想法`, day_count: create.days, requirements: create.requirements }); navigate(`/drafts/${draft.id}`); }
    catch (e) { setError(errorMessage(e)); } finally { setBusy(false); }
  }
  const today = localDate();
  const chosen = groups.find(g => g[0] === tab) || groups[0];
  const match = (text: string) => text.toLocaleLowerCase().includes(browse.query.trim().toLocaleLowerCase());
  const searching = !!browse.query.trim();
  const shownTrips = trips.filter(t => (searching || tripPhase(t, today) === tab) && match(`${t.title} ${t.destination} ${t.startDate} ${t.endDate}`));
  const shownDrafts = drafts.filter(d => match(`${d.title} ${d.city} ${d.requirements}`));
  const resultCount = searching ? shownDrafts.length + shownTrips.length : tab === 'drafts' ? shownDrafts.length : shownTrips.length;
  const draftCard = (d:Draft) => <article className="journeys-card journeys-trip-card draft-trip-card" key={d.id}>
    <Suspense fallback={null}><JourneyCityCover city={d.city}/></Suspense><span className="journeys-chip">草稿 · {d.status==="cancelled"?"已暂停，可恢复":d.plan?.schedule_constraints?.start_date||"日期未定"}</span>
    <h3>{d.title}</h3><p><MapPin size={14}/>{d.city} · {d.day_count}天</p>
    <p className="draft-excerpt">{d.requirements||"打开草稿，继续安排想去的地方。"}</p>
    <Link to={`/drafts/${d.id}`} aria-label={d.title+" · "+(d.status==="cancelled"?"查看和恢复":"继续筹划")}><strong>{d.status==="cancelled"?"查看和恢复":"继续筹划"}<ArrowRight size={16}/></strong></Link></article>;
  const tripCard = (t: Trip) => {
    const phase = tripPhase(t, today);
    const content = t.activityCount === 0 && !t.arrangementCount ? '待生成日程' : t.activityCount === 0 ? '有事项待排程' : t.activityCount == null ? '打开查看日程' : '已有日程';
    const stage = t.status === 'archived' || t.archivedAt ? '已归档' : phase === 'active' ? '旅行日期进行中' : phase === 'history' ? '旅行日期已结束' : '旅行日期尚未开始';
    return <article className="journeys-card journeys-trip-card formal-trip-card" key={`trip-${t.id}`}>
      {t.id === CHENGDU_DEMO_ID ? <ChengduDemoGallery tripId={t.id} compact/>
        : <Suspense fallback={null}><JourneyCityCover city={t.destination}/></Suspense>}
      <Link className="journeys-trip-link" to={`/trips/${t.id}`}>
        <CalendarDays /><span className="journeys-chip">{content}</span>
        <h3>{t.title}</h3>
        <p><MapPin size={14} />{t.destination}</p>
        <p className="journeys-card-dates">{t.startDate} — {t.endDate}<span className="journeys-phase-label">{stage}</span></p>
        <strong>{t.status === 'archived' || phase === 'history' ? '回看与管理旅行' : t.activityCount === 0 ? '继续筹划' : phase === 'active' ? '继续今天的旅行' : '查看出发安排'}<ArrowRight size={16} /></strong>
      </Link>
    </article>;
  };
  return <main className={`journeys-page ${handbookEnabled()?"handbook-list":""}`}><div className="journeys-heading"><div><span className="journeys-eyebrow">YOUR NEXT CHAPTER</span><h1>{isNew ? "从一个旅行想法开始" : "我的安排"}</h1><p>{isNew ? "不必先确定日期，留下目的地和想怎么玩。" : "想法、已经确认的安排，以及正在发生的旅行。"}</p></div>{!isNew && <div className="journeys-heading-actions"><Link className="journeys-primary" to="/drafts/new"><FilePenLine size={17} />开始筹划旅行</Link><Link className="journeys-secondary" to="/">和助手聊聊</Link></div>}</div>
    {error && <div role="alert" className="journeys-notice">{error}<button onClick={() => void load()}>重新读取</button></div>}
    {isNew ? <><Link className="journeys-back" to="/trips">← 返回旅程</Link><form className="journeys-card journeys-create" onSubmit={submit}><label>想去哪里<input required maxLength={100} placeholder="输入城市或目的地" value={create.city} onChange={e => setCreate({ ...create, city: e.target.value })} /></label><label>为这次旅行起个名字<input maxLength={200} placeholder="可留空" value={create.title} onChange={e => setCreate({ ...create, title: e.target.value })} /></label><label>玩几天<input required type="number" min={1} max={14} value={create.days} onChange={e => setCreate({ ...create, days: Number(e.target.value) })} /></label><label>你想怎样度过这几天<textarea maxLength={3000} placeholder="同行人、节奏、特别想去的地方，或需要避免的安排" value={create.requirements} onChange={e => setCreate({ ...create, requirements: e.target.value })} /></label><button className="journeys-primary" disabled={busy}>{busy ? "正在创建…" : "开始筹划"}<ArrowRight size={17} /></button></form></> : <>
    <div className="journeys-tabs" role="tablist" aria-label="旅程阶段">{groups.map(([key, label]) => <button role="tab" aria-selected={!searching && tab === key} className={!searching && tab === key ? "selected" : ""} key={key} onClick={() => { setTab(key); setBrowse({ query: '', limit: 12 }); }}>{label}<span>{key === "drafts" ? drafts.length : trips.filter(t => tripPhase(t, today) === key).length}</span></button>)}</div>
    <label className="journeys-list-search">查找我的旅程<input placeholder="搜索全部阶段：名称、目的地或日期" value={browse.query} onChange={e => setBrowse({ query: e.target.value, limit: 12 })} /></label>
    <section aria-label={searching ? '全部阶段搜索结果' : chosen[1]}><div className="journeys-search-status"><h2>{searching ? `全部阶段 · ${resultCount}个匹配` : chosen[1]}</h2>{searching && <button className="journeys-search-clear" onClick={() => setBrowse({ query: '', limit: 12 })}>清除搜索</button>}</div><p className="journeys-muted">{searching ? '同时查找草稿、即将出发、正在旅行和过去归档的安排。' : chosen[2]}</p>
      {loading ? <p role="status">正在读取你的旅程…</p> : <div className="journeys-grid">{searching ? [...shownDrafts.map(draftCard), ...shownTrips.map(tripCard)].slice(0, browse.limit) : tab === 'drafts' ? shownDrafts.slice(0, browse.limit).map(draftCard) : shownTrips.slice(0, browse.limit).map(tripCard)}{resultCount === 0 && !error && <Empty label={searching ? `没有与“${browse.query.trim()}”匹配的安排` : tab === 'drafts' ? '还没有旅行草稿' : `暂无${chosen[1]}`} detail={searching ? '已搜索全部阶段，试试其他名称、目的地或日期，也可以直接开始新的筹划。' : '从一个旅行想法开始，先记下目的地和想怎么玩。'} />}</div>}
      {resultCount > browse.limit && <button className="journeys-secondary" onClick={() => setBrowse({ ...browse, limit: browse.limit + 12 })}>查看更多旅程（已显示{browse.limit}条）</button>}
    </section>{handbookEnabled()&&<SavedIntentionsPanel trips={trips} onChanged={()=>void load()}/>}</>}
  </main>;
}
function Empty({ label, detail }: { label: string; detail: string }) { return <div className="journeys-empty"><Compass size={30} /><h3>{label}</h3><p>{detail}</p><div className="journeys-heading-actions"><Link className="journeys-primary" to="/drafts/new">开始筹划旅行</Link><Link to="/explore">去探索目的地</Link></div></div>; }

