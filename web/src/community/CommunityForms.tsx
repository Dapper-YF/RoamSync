import { useEffect, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useAccount } from "../auth/AccountProvider";
import { ApiTripPlanningRepository } from "../data/apiTripPlanningRepository";
import type { DayPlan, Trip } from "../domain/types";
import { localDate } from "../journeys/journeyApi";
import { createRequestId } from "../utils/createRequestId";
import { CommunityBack, CoverPhoto, PostContent, usePost } from "./CommunityPage";
import { CommunityError, cityName, formatCost, formatTime, kindLabel, postJson, readError, request, type Cover, type ImportPreview, type Post, type PostKind } from "./communityApi";
import type { CommunityProfile } from "./CommunityCenter";
import { CommunityImagesField } from "./CommunityMedia";
import { useCommunityData } from "./communityData";

const tripsRepository = new ApiTripPlanningRepository();

function useTrips() {
  const [trips, setTrips] = useState<Trip[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    tripsRepository.listTrips().then(items => { if (active) setTrips(items); })
      .catch(reason => { if (active) setError(readError(reason)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [retry]);
  return { trips, addTrip: (trip: Trip) => setTrips(items => [trip, ...items]),
    loading, error, retry: () => setRetry(n => n + 1) };
}

function useDays(tripId: string) {
  const [result, setResult] = useState<{ tripId: string; days: DayPlan[] }>({ tripId: "", days: [] });
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let active = true;
    setError("");
    if (tripId) tripsRepository.getDays(tripId).then(days => { if (active) setResult({ tripId, days }); })
      .catch(reason => { if (active) setError(readError(reason)); });
    return () => { active = false; };
  }, [tripId, retry]);
  return { days: result.tripId === tripId ? result.days : [],
    waiting: !!tripId && result.tripId !== tripId && !error, error, retry: () => setRetry(n => n + 1) };
}

function ReadStatus({ loading, error, retry }: { loading: boolean; error: string; retry: () => void }) {
  if (loading) return <p role="status">正在读取行程…</p>;
  return error ? <p role="alert">{error} <button className="community-button" type="button" onClick={retry}>重试</button></p> : null;
}

export function SharePage() {
  const account = useAccount();
  const [params] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const preferredTrip = params.get("trip") || "";
  const preferredDay = params.get("day") || "";
  const [kind, setKind] = useState<PostKind>(preferredTrip ? "route" : "journal");
  const [tripId, setTripId] = useState(preferredTrip);
  const [dayId, setDayId] = useState(preferredDay);
  const [selected, setSelected] = useState<string[]>([]);
  const [author, setAuthor] = useState("");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [typedCity, setTypedCity] = useState("");
  const [shareCosts, setShareCosts] = useState(false);
  const [cover, setCover] = useState("");
  const [covers, setCovers] = useState<Cover[]>([]);
  const [preview, setPreview] = useState<(Post & { fingerprint: string }) | null>(null);
  const [requestId, setRequestId] = useState("");
  const [mediaIds, setMediaIds] = useState<string[]>([]);
  const [uploading, setUploading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const tripList = useTrips();
  const dayList = useDays(kind === "route" ? tripId : "");
  const profile = useCommunityData<CommunityProfile>(request, account?.state?.user ? "/me" : null);
  const writingBlocked = profile.data?.can_publish === false;
  const displayAuthor = profile.data?.nickname || author;
  const city = cityName(kind === "route" ? tripList.trips.find(trip => trip.id === tripId)?.destination || "" : typedCity);
  const day = dayList.days.find(item => item.id === dayId);
  const back = typeof location.state?.back === "string" && location.state.back.startsWith("/discover?")
    ? location.state.back : undefined;
  const tripBack = preferredTrip && preferredDay
    ? `/trips/${encodeURIComponent(preferredTrip)}?${new URLSearchParams({ day: preferredDay })}`
    : undefined;

  useEffect(() => {
    const controller = new AbortController();
    setCovers([]);
    setCover("");
    if (!city) return;
    const timer = setTimeout(() => {
      request<{ items: Cover[] }>(`/covers?city=${encodeURIComponent(city)}`, { signal: controller.signal })
        .then(response => { if (!controller.signal.aborted) setCovers(response.items); }).catch(() => {});
    }, 250);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [city]);

  function shareData() {
    return {
      kind, title, author: displayAuthor, body, city, cover: cover || null,
      day_id: kind === "route" ? day?.id : undefined,
      activity_ids: kind === "route" ? selected : [],
      share_costs: kind === "route" && shareCosts,
      media_ids: mediaIds,
    };
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || uploading || profile.loading || writingBlocked) return;
    setBusy(true);
    setError("");
    try {
      if (preview) {
        const post = await postJson<Post>("/posts", { ...shareData(), fingerprint: preview.fingerprint, request_id: requestId });
        navigate(`/discover/${post.id}`, { replace: true, state: { back } });
      } else {
        setPreview(await postJson<Post & { fingerprint: string }>("/share/preview", shareData()));
        setRequestId(createRequestId());
      }
    } catch (e) {
      setError(readError(e));
      if (e instanceof CommunityError && e.status === 409) setPreview(null);
    } finally { setBusy(false); }
  }

  return <main className="community community-narrow">
    <CommunityBack to={tripBack || back}>{tripBack ? "返回行程" : "返回发现"}</CommunityBack>
    <form className="community-panel community-form" onSubmit={submit}>
      <h1>{preview ? "发布预览" : "分享见闻"}</h1>
      {writingBlocked && <p role="status">{profile.data?.read_only ? "社区暂时处于只读状态。" : profile.data?.restriction_reason || "当前账号暂时无法发表分享。"}</p>}
      {preview ? <div className="community-review"><PostContent post={preview} /></div> : <fieldset disabled={busy || writingBlocked}>
        <label>内容类型<select value={kind} onChange={e => setKind(e.target.value as PostKind)}>
          {Object.entries(kindLabel).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
        </select></label>
        <div className="community-form-row">
          <label>公开昵称<input required maxLength={30} value={displayAuthor} readOnly={!!profile.data?.nickname} onChange={e => setAuthor(e.target.value)} /></label>
          {kind === "route"
            ? <label>旅行<select required value={tripId} onChange={e => {
              setTripId(e.target.value); setDayId(""); setSelected([]);
            }}><option value="">选择旅行</option>{tripList.trips.map(trip => <option value={trip.id} key={trip.id}>{trip.title}</option>)}</select></label>
            : <label>城市<input required maxLength={100} value={typedCity} onChange={e => setTypedCity(e.target.value)} placeholder="例如 厦门" /></label>}
        </div>
        {kind === "route" && <>
          <ReadStatus {...tripList} />
          <ReadStatus {...dayList} loading={dayList.waiting} />
          <label>日期<select required value={dayId} onChange={e => { setDayId(e.target.value); setSelected([]); }}>
            <option value="">选择日期</option>
            {dayList.days.map(item => <option value={item.id} key={item.id}>{item.date}</option>)}
          </select></label>
          {day && <div className="community-checkboxes">
            <strong>选择要公开的站点</strong>
            <p>只带入勾选的地点、相对时间和停留时长。费用由你决定是否公开。</p>
            {day.activities.filter(item => item.status !== "skipped").map(item => <label key={item.id}>
              <input type="checkbox" checked={selected.includes(item.id)} onChange={e => setSelected(ids =>
                e.target.checked ? [...ids, item.id] : ids.filter(id => id !== item.id)
              )} />{item.scheduledTime} {item.originalName || item.name}
            </label>)}
            {!day.activities.some(item => item.status !== "skipped") && <p>这一天还没有可分享的站点。</p>}
            <label><input type="checkbox" checked={shareCosts} onChange={e => setShareCosts(e.target.checked)} />公开站点的计划花费（四舍五入到元）</label>
          </div>}
        </>}
        <label>标题<input required maxLength={80} value={title} onChange={e => setTitle(e.target.value)} /></label>
        <label>想分享什么？<textarea required maxLength={2400} rows={5} value={body} onChange={e => setBody(e.target.value)} /></label>
        {profile.data?.uploads_enabled && <CommunityImagesField ids={mediaIds} setIds={setMediaIds} canUpload={!writingBlocked} onBusy={setUploading} />}
        {!!covers.length && <div className="community-checkboxes">
          <strong>封面（选填）</strong>
          <div className="community-cover-options">
            {covers.map(item => <button key={item.filename} type="button" aria-label={item.title}
              aria-pressed={cover === item.filename} onClick={() => setCover(cover === item.filename ? "" : item.filename)}>
              <CoverPhoto cover={item} />
            </button>)}
          </div>
        </div>}
      </fieldset>}
      {preview && <p>确认后，分享内容和所选图片将立即公开。</p>}
      {error && <p role="alert">{error}</p>}
      <div className="community-actions">
        {preview && <button className="community-button" type="button" disabled={busy} onClick={() => { setPreview(null); setError(""); }}>返回编辑</button>}
        <button className="community-button primary" disabled={busy || uploading || profile.loading || writingBlocked || kind === "route" && (!day || !selected.length)}>{preview ? "确认发布" : "预览分享"}</button>
      </div>
    </form>
  </main>;
}

export function ImportPage() {
  const { postId = "" } = useParams();
  const { post, error, refresh } = usePost(postId);
  const { state } = useLocation();
  return <main className="community community-narrow">
    <CommunityBack to={`/discover/${encodeURIComponent(postId)}`} state={typeof state?.back === "string" ? { back: state.back } : undefined}>返回分享</CommunityBack>
    {error && <p className="community-state" role="alert">{error} <button className="community-button" onClick={refresh}>重试</button></p>}
    {!post && !error && <p role="status">正在读取路线…</p>}
    {post && (post.stops.length > 0 ? <ImportForm post={post} key={post.id} /> : <p>这条分享没有可加入的路线。</p>)}
  </main>;
}

function ImportForm({ post }: { post: Post }) {
  const tripList = useTrips();
  const [tripId, setTripId] = useState("");
  const dayList = useDays(tripId);
  const [dayId, setDayId] = useState("");
  const [date, setDate] = useState(localDate);
  const [startTime, setStartTime] = useState("14:00");
  const [indices, setIndices] = useState(() => post.stops.map((_, index) => index));
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [requestId, setRequestId] = useState("");
  const [result, setResult] = useState<{ trip_id: string; day_id: string; count: number }>();
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const matches = tripList.trips.filter(trip => trip.status !== "archived" && cityName(trip.destination) === post.city);
  const day = dayList.days.find(item => item.id === dayId) || dayList.days[0];
  const postPath = `/posts/${post.id}`;

  function resetPreview() {
    setPreview(null);
    setError("");
  }

  async function create(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    resetPreview();
    try {
      const point = post.stops[0];
      const trip = await tripsRepository.createTrip({
        title: post.city + " · 新行程", destination: post.city, destinationAdcode: "", destinationCitycode: "",
        center: [point.longitude, point.latitude], accommodation: "", startDate: date,
        endDate: date, totalBudgetFen: null, dailyBudgetFen: null,
      });
      tripList.addTrip(trip);
      setDayId("");
      setTripId(trip.id);
      setNotice("已创建一天的行程。预览并确认后，所选站点才会加入。");
    } catch (e) { setError(readError(e)); }
    finally { setBusy(false); }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!day || !indices.length) return;
    setBusy(true);
    setError("");
    const data = { day_id: day.id, start_time: startTime, stop_indices: indices };
    try {
      if (preview) {
        setResult(await postJson(`${postPath}/imports`, { ...data, expected_version: preview.version, request_id: requestId }));
      } else {
        setPreview(await postJson(`${postPath}/import-preview`, data));
        setRequestId(createRequestId());
      }
    } catch (e) {
      setError(readError(e));
      if (e instanceof CommunityError && e.status === 409) setPreview(null);
    } finally { setBusy(false); }
  }

  if (result) return <div className="community-panel">
    <h1>已加入 {result.count} 个站点</h1>
    <p>在「我的行程」里可以继续调整时间和预算。</p>
    <Link className="community-button primary" to={`/trips/${result.trip_id}?day=${result.day_id}`}>查看当天行程</Link>
  </div>;

  return <section className="community-panel community-form">
    <h1>加入我的行程</h1><p>{post.title} · {post.city}</p>
    <ReadStatus {...tripList} />
    {notice && <p role="status">{notice}</p>}
    {matches.length === 0 && !tripList.loading && !tripList.error && <form onSubmit={create}>
      <p>你在 {post.city} 还没有可用行程。先选一天创建。</p>
      <label>出发日期<input type="date" value={date} required onChange={e => setDate(e.target.value)} /></label>
      <button className="community-button" disabled={busy}>创建行程</button>
    </form>}
    {!!matches.length && <form onSubmit={submit}>
      <fieldset disabled={busy}>
        <label>目标行程<select required value={tripId} onChange={e => { setTripId(e.target.value); setDayId(""); resetPreview(); }}>
          <option value="">选择 {post.city} 的行程</option>
          {matches.map(trip => <option key={trip.id} value={trip.id}>{trip.title}</option>)}
        </select></label>
        <ReadStatus {...dayList} loading={dayList.waiting} />
        <div className="community-form-row">
          <label>日期<select required value={day?.id || ""} onChange={e => { setDayId(e.target.value); resetPreview(); }}>
            <option value="">选择日期</option>
            {dayList.days.map(item => <option value={item.id} key={item.id}>{item.date}</option>)}
          </select></label>
          <label>开始时间<input type="time" required value={startTime} onChange={e => { setStartTime(e.target.value); resetPreview(); }} /></label>
        </div>
        <div className="community-checkboxes">
          <strong>选择想去的站点</strong>
          {post.stops.map((stop, index) => <label key={index}>
            <input type="checkbox" checked={indices.includes(index)} onChange={e => {
              setIndices(items => e.target.checked ? [...items, index] : items.filter(item => index !== item));
              resetPreview();
            }} />{stop.name} · {stop.duration_minutes} 分钟
          </label>)}
        </div>
      </fieldset>
      {preview && <div className="community-review" aria-live="polite">
        <h2>{preview.date} 行程预览</h2>
        <ul>{preview.stops.map(stop => <li key={stop.index}>{formatTime(stop.start_minute)} · {stop.name} · {stop.duration_minutes} 分钟</li>)}</ul>
        <p>已知新增花费 {formatCost(preview.added_fen)} · 当天已知计划花费 {formatCost(preview.planned_fen)}
          {preview.daily_budget_fen !== null && ` / 预算 ${formatCost(preview.daily_budget_fen)}`}</p>
        {!!preview.unknown_costs && <p>{preview.unknown_costs} 个站点未提供费用估算。</p>}
        {preview.daily_budget_fen !== null && preview.planned_fen > preview.daily_budget_fen && <p role="status">已知计划花费超出当天预算。</p>}
        {!!preview.conflicts.length && <ul role="alert">{preview.conflicts.map(conflict => <li key={conflict}>{conflict}</li>)}</ul>}
      </div>}
      <button className="community-button primary" disabled={!day || !indices.length || busy || !!preview?.conflicts.length}>
        {preview ? "确认加入" : "预览安排"}
      </button>
    </form>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
