import { useEffect, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ArrowRight, Briefcase, ChevronRight, FileText, Plus, Search } from "lucide-react";
import { ApiTripPlanningRepository } from "../data/apiTripPlanningRepository";
import type { Draft } from "../data/draftRepository";
import type { Trip } from "../domain/types";
import { errorMessage, journeyDrafts } from "./journeyApi";
import { useJourneyScene } from "./continuity";
import { handbookEnabled } from "./handbookModel";
import { SavedIntentionsPanel } from "./SavedIntentionsPanel";
import { TripFeatured, type TripFeaturedRecord } from "./TripFeatured";
import "./journeys.css";
import "./handbook.css";
import "./TripManagement.css";
import "./TripList.css";

const tripsRepository = new ApiTripPlanningRepository();

// These IDs belong to the backend demo seed. A personal trip can use any title.
const reservedDemoIds = new Set([1, 2, 3].map(number => `00000000-0000-4000-8000-${String(number).padStart(12, "0")}`));
const filters = [["all", "全部"], ["drafts", "草稿"], ["saved", "已保存"]] as const;
type TripFilter = typeof filters[number][0];

export function JourneysPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const isNew = location.pathname === "/drafts/new";
  const searchOpen = new URLSearchParams(location.search).has("search");
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [trips, setTrips] = useState<Trip[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [filter, setFilter] = useJourneyScene<TripFilter>("list-filter", "all");
  const [selectedId, setSelectedId] = useJourneyScene<string | null>("selected-trip", null);
  const [create, setCreate] = useJourneyScene("create", { city: "", title: "", requirements: "", days: 3 });
  const [busy, setBusy] = useState(false);
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(12);

  async function load() {
    setLoading(true);
    setError("");
    const results = await Promise.allSettled([journeyDrafts.list(), tripsRepository.listTrips()]);
    const [draftResult, tripResult] = results;
    if (draftResult.status === "fulfilled") setDrafts(draftResult.value);
    if (tripResult.status === "fulfilled") setTrips(tripResult.value.filter(trip => !reservedDemoIds.has(trip.id)));
    setError(results.flatMap(result => result.status === "rejected" ? [errorMessage(result.reason)] : []).join(" "));
    setLoading(false);
  }

  useEffect(() => {
    if (!isNew) void load();
  }, [isNew]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const city = create.city.trim();
      const draft = await journeyDrafts.create({
        city,
        title: create.title.trim() || `${city}旅行想法`,
        day_count: create.days,
        requirements: create.requirements,
      });
      setFilter("drafts");
      setSelectedId(`draft:${draft.id}`);
      navigate(`/drafts/${draft.id}`);
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy(false);
    }
  }

  const notice = error && (
    <div role="alert" className="journeys-notice">
      {error}{!isNew && <button onClick={() => void load()}>重新读取</button>}
    </div>
  );
  if (isNew) {
    return (
      <main className="journeys-page v6-trips">
        <Link className="journeys-back" to="/trips">← 返回我的行程</Link>
        <div className="journeys-heading">
          <div><h1>从一个旅行想法开始</h1><p>不必先确定日期，留下目的地和想怎么玩。</p></div>
        </div>
        {notice}
        <form className="journeys-card journeys-create" onSubmit={submit}>
          <label>想去哪里<input required maxLength={100} placeholder="输入城市或目的地" value={create.city} onChange={event => setCreate({ ...create, city: event.target.value })} /></label>
          <label>为这次旅行起个名字<input maxLength={200} placeholder="可留空" value={create.title} onChange={event => setCreate({ ...create, title: event.target.value })} /></label>
          <label>玩几天<input required type="number" min={1} max={14} value={create.days} onChange={event => setCreate({ ...create, days: Number(event.target.value) })} /></label>
          <label>你想怎样度过这几天<textarea maxLength={3000} placeholder="同行人、节奏、特别想去的地方，或需要避免的安排" value={create.requirements} onChange={event => setCreate({ ...create, requirements: event.target.value })} /></label>
          <button className="journeys-primary" disabled={busy}>{busy ? "正在创建…" : "开始筹划"}<ArrowRight size={16} /></button>
        </form>
      </main>
    );
  }

  const search = searchOpen ? query.trim().toLocaleLowerCase() : "";
  const matches = (text: string) => text.toLocaleLowerCase().includes(search);
  const displayedFilter = search ? "all" : filter;
  const shownDrafts = displayedFilter === "saved" ? [] : drafts.filter(draft => matches(`${draft.title} ${draft.city} ${draft.requirements}`));
  const shownTrips = displayedFilter === "drafts" ? [] : trips.filter(trip => matches(`${trip.title} ${trip.destination} ${trip.startDate} ${trip.endDate}`));
  const records: TripFeaturedRecord[] = [
    ...shownDrafts.map(draft => ({ kind: "draft" as const, draft })),
    ...shownTrips.map(trip => ({ kind: "saved" as const, trip })),
  ];
  const featured = records.find(record => recordKey(record) === selectedId) ?? records[0];
  const visibleRecords = records.slice(0, limit);
  if (featured && !visibleRecords.includes(featured)) visibleRecords.push(featured);
  function updateQuery(value: string) {
    setQuery(value);
    setLimit(12);
  }
  return (
    <main className="journeys-page v6-trips">
      <div className="journeys-heading">
        <div><h1>我的行程</h1><p>查看对话中生成的草稿和确认保存的安排。</p></div>
        <Link className="journeys-primary" to="/drafts/new"><Plus size={16} />新建行程</Link>
      </div>
      {notice}
      <div className="v6-trip-workbench">
        <section className="v6-trip-picker" aria-label="选择行程">
          <div className="v6-trip-filters" role="group" aria-label="按行程状态筛选">
            {filters.map(([value, label]) => (
              <button type="button" aria-pressed={displayedFilter === value} key={value} onClick={() => {
                setFilter(value);
                updateQuery("");
              }}>{label}</button>
            ))}
          </div>
          {searchOpen && (
            <div className="v6-trip-search">
              <label><Search size={16} aria-hidden="true" /><input type="search" autoFocus aria-label="搜索行程" placeholder="名称、目的地或日期" value={query} onChange={event => updateQuery(event.target.value)} /></label>
              <Link to={location.pathname} onClick={() => updateQuery("")}>关闭</Link>
            </div>
          )}
          {search && <p className="v6-trip-feedback" role="status">找到 {records.length} 个行程</p>}
          {loading && <p className="v6-trip-feedback" role="status">正在读取行程…</p>}
          {!!visibleRecords.length && (
            <ul className="v6-trip-options">
              {visibleRecords.map(record => {
                const id = recordKey(record);
                return <li key={id}><TripOption record={record} active={record === featured} onSelect={() => setSelectedId(id)} /></li>;
              })}
            </ul>
          )}
          {records.length > visibleRecords.length && <button className="v6-trip-more" onClick={() => setLimit(limit + 12)}>显示更多行程</button>}
        </section>
        {featured ? <TripFeatured key={recordKey(featured)} record={featured} /> : !loading && !error && (
          <div className="v6-trip-empty" role="status">
            <span className="v6-trip-empty-icon"><Briefcase size={22} aria-hidden="true" /></span>
            <strong>{search ? `没有与“${query.trim()}”匹配的行程` : displayedFilter === "drafts" ? "还没有草稿" : displayedFilter === "saved" ? "还没有已保存的行程" : "还没有行程"}</strong>
            {!search && <p>{displayedFilter === "saved" ? "确认保存后，可以在这里查看旅行的逐日安排。" : <>在 <Link to="/">AI 聊天</Link> 里筹划，或新建行程。</>}</p>}
          </div>
        )}
      </div>
      {handbookEnabled() && <SavedIntentionsPanel trips={trips} onChanged={() => void load()} hideWhenEmpty />}
    </main>
  );
}

function recordKey(record: TripFeaturedRecord) {
  return record.kind === "draft" ? `draft:${record.draft.id}` : `saved:${record.trip.id}`;
}

function TripOption({ record, active, onSelect }: { record: TripFeaturedRecord; active: boolean; onSelect: () => void }) {
  const isDraft = record.kind === "draft";
  const Icon = isDraft ? FileText : Briefcase;
  const title = isDraft ? record.draft.title : record.trip.title;
  const status = isDraft
    ? record.draft.status === "cancelled" ? "草稿 · 已暂停" : `草稿 · ${record.draft.day_count} 天`
    : record.trip.status === "archived" || record.trip.archivedAt ? "已归档" : record.trip.destination;
  return (
    <button type="button" className="v6-trip-option" aria-label={`查看${title}概览`} aria-pressed={active} onClick={onSelect}>
      <span className="v6-trip-option-icon"><Icon size={17} aria-hidden="true" /></span>
      <span className="v6-trip-option-copy"><strong>{title}</strong><small>{status}</small></span>
      <ChevronRight className="v6-trip-option-chevron" size={16} aria-hidden="true" />
    </button>
  );
}
