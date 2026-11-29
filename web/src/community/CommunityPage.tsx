import { ArrowLeft, Flag, Heart, Image, MapPin, PenLine } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useAccount } from "../auth/AccountProvider";
import { publicPath } from "../auth/runtime";
import { Avatar } from "../discovery/WorkspaceNavigation";
import { MapCanvas } from "../components/MapCanvas";
import type { Activity, RouteLeg } from "../domain/types";
import { CommunityError, formatCost, kindLabel, readError, request, type Cover, type Feed, type Post } from "./communityApi";
import { CommunityImage, CommunityImageGallery } from "./CommunityMedia";
import { CommunityReportForm } from "./CommunityReportForm";
import "./community.css";

const filters = [["", "推荐"], ["journal", "游记"], ["place", "地点"], ["route", "路线"]] as const;
const durations = [["", "不限时长"], ["half_day", "半天"], ["full_day", "一天"]] as const;
const mapPadding: [number, number, number, number] = [42, 42, 42, 42];
const emptyLegs: RouteLeg[] = [];

function routeSummary(post: Post) {
  const lastMinute = post.duration_minutes ?? Math.max(...post.stops.map(stop => stop.offset_minutes + stop.duration_minutes));
  const hours = Math.floor(lastMinute / 60);
  const minutes = lastMinute % 60;
  const time = [hours && `${hours} 小时`, minutes && `${minutes} 分钟`].filter(Boolean).join(" ");
  const quoted = post.stops.filter(stop => stop.cost_fen !== null);
  const cost = quoted.reduce((total, stop) => total + (stop.cost_fen ?? 0), 0);
  return [time && `约 ${time}`, quoted.length && `${quoted.length < post.stops.length ? "已知费用" : "站点费用"}约 ${formatCost(cost)}`]
    .filter(Boolean).join(" · ");
}

export function CoverPhoto({ cover }: { cover: Cover | null }) {
  const [failed, setFailed] = useState(false);
  if (!cover || failed) return <div className="community-cover-fallback" aria-hidden="true"><Image size={30} /></div>;
  return <img src={publicPath(`/api/v1/media/place-images/${encodeURIComponent(cover.filename)}`)}
    alt={cover.title} loading="lazy" onError={() => setFailed(true)} />;
}

export function CoverCredit({ cover }: { cover: Cover }) {
  return <small className="community-credit">封面由 <a href={cover.url} target="_blank" rel="noreferrer">{cover.author}</a> 提供
    {' · '}<a href={cover.license_url} target="_blank" rel="noreferrer">{cover.license}</a> · {cover.changes}</small>;
}

export function CommunityPage() {
  const account = useAccount();
  const location = useLocation();
  const [params, setParams] = useSearchParams();
  const city = params.get("city") || "";
  const requestedKind = params.get("kind") || "";
  const kind = filters.some(([key]) => key === requestedKind) ? requestedKind : "";
  const requestedDuration = params.get("duration") || "";
  const duration = kind === "route" && durations.some(([key]) => key === requestedDuration) ? requestedDuration : "";
  const mine = params.get("mine") === "1" && !!account?.state?.user;
  const paramsKey = JSON.stringify([city, kind, duration, mine]);
  const [feedState, setFeedState] = useState<{ key: string; data: Feed }>();
  const [page, setPage] = useState<{ key: string; offset: number }>();
  const feed = feedState?.key === paramsKey ? feedState.data : undefined;
  const offset = page?.key === paramsKey ? page.offset : 0;
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const query = new URLSearchParams({ offset: String(offset) });
    if (city) query.set("city", city);
    if (kind) query.set("kind", kind);
    if (duration) query.set("duration", duration);
    if (mine) query.set("mine", "true");
    setError("");
    setLoading(true);
    request<Feed>(`/posts?${query}`, { signal: controller.signal })
      .then(result => {
        if (controller.signal.aborted) return;
        setFeedState(current => ({
          key: paramsKey,
          data: offset && current?.key === paramsKey ? {
            ...result, items: [...current.data.items, ...result.items.filter(item => !current.data.items.some(existing => item.id === existing.id))],
          } : result,
        }));
      })
      .catch(failure => { if (!controller.signal.aborted) setError(readError(failure)); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [city, kind, duration, mine, offset, paramsKey, retry]);

  function filter(name: string, value: string) {
    setPage(undefined);
    const next = new URLSearchParams(params);
    if (value) next.set(name, value); else next.delete(name);
    if (name === "kind" && value !== "route") next.delete("duration");
    setParams(next);
  }

  function bookmarkChanged(post: Post, bookmarked: boolean) {
    setFeedState(current => current?.key === paramsKey ? { ...current, data: { ...current.data, items: mine && !bookmarked
      ? current.data.items.filter(item => item.id !== post.id)
      : current.data.items.map(item => item.id === post.id ? { ...item, bookmarked } : item) } } : current);
  }

  return <main className="community">
    <div className="community-heading">
      <div><h1>发现</h1><select aria-label="城市" value={city} onChange={event => filter("city", event.target.value)}>
        <option value="">全部城市</option>
        {[...new Set([...(feedState?.data.cities ?? []), ...(city ? [city] : [])])].map(name => <option key={name}>{name}</option>)}
      </select></div>
      {account && <div>
        {account.state?.user && <Link className="community-button" to="/discover/me">我的社区</Link>}
        {(account.state?.staff_roles?.length ?? 0) > 0 && <Link className="community-button" to="/admin/community">社区管理后台</Link>}
        <Link className="community-button" to="/discover/share" state={{ back: location.pathname + location.search }}><PenLine size={16} />分享见闻</Link>
      </div>}
    </div>
    <div className="community-filters" aria-label="社区筛选">
      {filters.map(([key, label]) => <button type="button" aria-pressed={key === kind} key={key} onClick={() => {
        if (key !== kind) filter("kind", key);
      }}>{label}</button>)}
      {account && <button className="community-my-favorites" type="button" aria-pressed={mine} onClick={() => {
        if (account.requireLogin("登录后可以查看收藏的社区分享。")) filter("mine", mine ? "" : "1");
      }}><Heart size={15} />我的收藏</button>}
    </div>
    {kind === "route" && <div className="community-filters community-durations" aria-label="路线时长">
      {durations.map(([key, label]) => <button type="button" key={key} aria-pressed={key === duration}
        onClick={() => { if (key !== duration) filter("duration", key); }}>{label}</button>)}
    </div>}
    {error && <p role="alert" className="community-state">{error} <button className="community-button" onClick={() => setRetry(n => n + 1)}>重试</button></p>}
    {loading && !feed && <p role="status" className="community-state">正在读取分享…</p>}
    {!loading && !error && !feed?.items.length && <p className="community-state">{mine ? "还没有符合条件的收藏。" : "这里还没有分享。可以换一个城市或内容类型。"}</p>}
    <div key={paramsKey} className="community-grid">
      {feed?.items.map((post, index) => <article className="community-card" key={post.id}>
        <Link className="community-card-link" to={`/discover/${post.id}`} state={{ back: location.pathname + location.search }}>
          <div className="community-card-photo">
            {post.media_ids?.[0] ? <CommunityImage key={post.media_ids[0]} id={post.media_ids[0]} label={post.title} fallback />
              : <CoverPhoto cover={post.cover} />}
            {post.stops.length > 0 && <span><MapPin size={14} />{post.stops.length} 个地点</span>}
          </div>
          <h2>{post.title}</h2>
        </Link>
        <div className="community-byline"><Avatar value={post.avatar ?? ([0, 1, 2] as const)[index % 3]} /><span>{post.author} · {post.city} · {kindLabel[post.kind]}{post.sample ? " · 示例" : ""}</span></div>
        {post.stops.length > 0 && <p className="community-route-summary">{routeSummary(post)}</p>}
        {account && <Bookmark post={post} onChange={value => bookmarkChanged(post, value)} iconOnly />}
      </article>)}
    </div>
    {feed?.next_offset != null && <button type="button" className="community-button community-more" disabled={loading}
      onClick={() => setPage({ key: paramsKey, offset: feed.next_offset! })}>{loading ? "加载中…" : "加载更多"}</button>}
  </main>;
}

export function Bookmark({ post, onChange, iconOnly }: { post: Post; onChange: (value: boolean) => void; iconOnly?: boolean }) {
  const account = useAccount();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const label = post.bookmarked ? "取消收藏" : "收藏";
  if (!account) return null;
  async function toggle() {
    if (!account?.requireLogin("登录后可以收藏这条分享。")) return;
    setBusy(true);
    setError("");
    try {
      await request(`/bookmarks/${post.id}`, { method: post.bookmarked ? "DELETE" : "PUT" });
      onChange(!post.bookmarked);
    } catch (failure) { setError(readError(failure)); }
    finally { setBusy(false); }
  }
  return <>
    <button type="button" className={iconOnly ? "community-card-bookmark" : "community-button"}
      aria-label={`${label}《${post.title}》`} aria-pressed={post.bookmarked} disabled={busy} onClick={() => void toggle()}>
      <Heart size={19} fill={post.bookmarked ? "currentColor" : "none"} />{!iconOnly && label}
    </button>
    {error && <p className="community-action-error" role="alert">{error}</p>}
  </>;
}

export function usePost(id: string) {
  const [post, setPost] = useState<Post>();
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setPost(undefined);
    setError("");
    request<Post>(`/posts/${encodeURIComponent(id)}`, { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setPost(value); })
      .catch(failure => { if (!controller.signal.aborted) setError(readError(failure)); });
    return () => controller.abort();
  }, [id, retry]);
  return { post: post?.id === id ? post : undefined, setPost, error, refresh: () => setRetry(n => n + 1) };
}

export function CommunityBack({ to = "/discover", children = "返回发现", state }: { to?: string; children?: string; state?: { back: string } }) {
  return <Link className="community-back" to={to} state={state}><ArrowLeft size={16} />{children}</Link>;
}

export function PostDetail() {
  const { postId = "" } = useParams();
  const { post, setPost, error, refresh } = usePost(postId);
  const location = useLocation();
  const navigate = useNavigate();
  const account = useAccount();
  const [withdraw, setWithdraw] = useState(false);
  const [reporting, setReporting] = useState(false);
  const [failure, setFailure] = useState("");
  const [busy, setBusy] = useState(false);
  const back = typeof location.state?.back === "string" && location.state.back.startsWith("/discover?")
    ? location.state.back : "/discover";
  async function remove() {
    if (!post) return;
    setBusy(true);
    try {
      await request(`/posts/${post.id}`, { method: "DELETE" });
      navigate(back, { replace: true });
    } catch (e) {
      if (e instanceof CommunityError && e.status === 404) refresh();
      setFailure(readError(e));
    } finally { setBusy(false); }
  }
  return <main className="community community-narrow">
    <CommunityBack to={back} />
    {error && <p role="alert" className="community-state">{error} <button className="community-button" onClick={refresh}>重试</button></p>}
    {!post && !error && <p role="status">正在读取分享…</p>}
    {post && <article className="community-panel">
      <PostContent post={post} />
      <div className="community-actions">
        <Bookmark post={post} onChange={bookmarked => setPost({ ...post, bookmarked })} />
        {account && post.stops.length > 0 && <Link className="community-button primary" to={`/discover/${post.id}/import`} state={{ back }}>加入我的行程</Link>}
        {post.can_withdraw && <>
          <Link className="community-button" to={`/discover/${post.id}/edit`}>编辑分享</Link>
          <button className="community-button" type="button" onClick={() => setWithdraw(true)}>撤回分享</button>
        </>}
        {account && !post.can_withdraw && !reporting && <button className="community-button" type="button"
          onClick={() => { if (account.requireLogin("登录后可提交举报。")) setReporting(true); }}><Flag size={16} />举报</button>}
      </div>
      {reporting && <CommunityReportForm key={post.id} postId={post.id} revision={post.revision}
        refresh={refresh} close={() => setReporting(false)} />}
      {withdraw && <div className="community-review">
        <p>撤回后，其他人将无法再看到这条分享。已经加入他们行程的站点仍可使用。</p>
        <div className="community-actions"><button type="button" className="community-button" disabled={busy} onClick={() => setWithdraw(false)}>取消</button>
          <button type="button" className="community-button primary" disabled={busy} onClick={() => void remove()}>确认撤回</button></div>
        {failure && <p role="alert">{failure}</p>}
      </div>}
    </article>}
  </main>;
}

export function PostContent({ post }: { post: Post }) {
  const [mapOpen, setMapOpen] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const pins = useMemo<Activity[]>(() => post.stops.map((stop, index) => ({
    id: String(index), placeId: String(index), name: stop.name, originalName: stop.name, category: stop.category,
    neighborhood: post.city, coordinates: [stop.longitude, stop.latitude], scheduledTime: "",
    durationMinutes: stop.duration_minutes, estimatedCostFen: stop.cost_fen ?? 0, importance: "normal",
    scheduleLocked: false, status: "planned", version: 1, updatedAt: "",
    source: { id: post.id, provider: "RoamSync", title: post.title, url: "", queriedAt: "", confidence: "medium" },
  })), [post]);
  return <>
    <header className="community-post-heading">
      <h1>{post.title}</h1>
      <p>{post.author} · {post.city} · {kindLabel[post.kind]}{post.sample ? " · 示例分享" : ""}</p>
    </header>
    {post.cover && <><div className="community-detail-photo"><CoverPhoto key={post.cover.filename} cover={post.cover} /></div><CoverCredit cover={post.cover} /></>}
    <CommunityImageGallery ids={post.media_ids ?? []} />
    <p className="community-body">{post.body}</p>
    {!!post.stops.length && <section className="community-stops">
      <h2>路线站点</h2>
      <p className="community-route-summary">{routeSummary(post)}</p>
      <button className="community-button" type="button" aria-expanded={mapOpen} onClick={() => setMapOpen(!mapOpen)}><MapPin size={16} />{mapOpen ? "收起地图" : "在地图上查看"}</button>
      {mapOpen && <div className="community-map"><MapCanvas activities={pins} routeLegs={emptyLegs} fitPadding={mapPadding} selectedActivityId={selected} onSelectActivity={setSelected} /></div>}
      <ol>{post.stops.map((stop, index) => <li key={index}>
        <strong>{stop.name}</strong>
        <small>{index === 0 ? "起点" : `出发后 ${stop.offset_minutes} 分钟`} · 停留 {stop.duration_minutes} 分钟{stop.cost_fen !== null ? ` · 约 ${formatCost(stop.cost_fen)}` : ""}</small>
      </li>)}</ol>
    </section>}
  </>;
}
