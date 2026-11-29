import { apiFetch } from "../auth/runtime";
import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { PlaceCover, PlaceGallery } from '../components/PlacePhotos';
import {
  Link,
  Route,
  Routes,
  Navigate,
  useLocation,
  useNavigate,
  useParams,
} from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Compass,
  ExternalLink,
  Heart,
  MapPin,
  Map,
  Navigation,
  Search,
  Sparkles,
  Star,
  Utensils,
  Landmark,
  Hotel,
  List,
} from "lucide-react";
import { PlaceContentRepository } from "../data/placeContentRepository";
import type { ExplorePlace, ExplorePoint } from "../domain/explore";
import {
  AssistantPage,
  TravelAssistantProvider,
  useOptionalTravelAssistant,
  useTravelAssistant,
} from "../product/TravelAssistant";
import { JourneyRoutePage } from "../journeyRouting";
import { NearbyPage } from "../nearby/NearbyPage";
import { JourneysPage, JourneyDraftPage, JourneyPage, type JourneyPageProps } from "../journeys";
import { ExploreMap } from "../product/ExploreMap";
import { readScene } from "../journeys/continuity";
import { DiscoveryState, useScene, type RouteState } from "./scene";
import { InterestWelcome, PreferencePanel } from "../product/PreferencePanel";
import { asDiscoveryFilters, useDiscoveryFilters } from "../product/discoveryPreferences";
import "../product/ProductExperience.css";
import "./discovery.css";
import { WorkspaceNavigation, WorkspaceTopbar, WorkspaceAvatar, AvatarSettings, useWorkspaceAvatar } from "./WorkspaceNavigation";
import "./workspace.css";
import "../product/AssistantLayout.css";
import { PrivatePage, useAccount } from "../auth/AccountProvider";
import { CommunityPage, PostDetail } from "../community/CommunityPage";
import { ImportPage, SharePage } from "../community/CommunityForms";
import { CommunityCenter, CommunityEditPage } from "../community/CommunityCenter";
import { ExampleJourney, GuestHome } from "../auth/GuestPages";
const repository = new PlaceContentRepository();
const CommunityAdminPage = lazy(() => import("../community/CommunityAdminPage"));
const categories = [
  ["all", "景点与美食", Compass],
  ["sight", "景点", Landmark],
  ["food", "餐饮", Utensils],
  ["hotel", "住宿", Hotel],
] as const;
export function DiscoveryApp() {
  const account = useAccount();
  const guest = !!account && !account.state?.user;
  const resumedDraft = account?.resume?.draft;
  useEffect(() => {
    if (account?.resume) account.markResumed();
  }, [account, resumedDraft]);
  return <DiscoveryState>{guest ? <Shell /> : <TravelAssistantProvider exploreRepository={repository} initialDraft={resumedDraft}><Shell /></TravelAssistantProvider>}</DiscoveryState>;
}
function Shell() {
  const assistant = useOptionalTravelAssistant();
  const account = useAccount();
  const { scene } = useScene();
  const location = useLocation();
  const navigate = useNavigate();
  const fullAssistantPage = !!assistant && (location.pathname === "/" || location.pathname === "/assistant");
  const explorationPage = location.pathname === "/explore" || location.pathname === "/nearby";
  const searchParams = new URLSearchParams(location.search);
  const nearbyMapPage = explorationPage && (location.pathname === "/nearby" || !["city", "q"].some(key => searchParams.has(key)));
  const avatar = useWorkspaceAvatar();
  const outlet = useRef<HTMLDivElement>(null);
  const scrollOnEntry = useRef(scene.scroll);
  scrollOnEntry.current = scene.scroll;
  useLayoutEffect(() => {
    const area = outlet.current;
    if (!area) return;
    if (location.hash === "#avatar-settings") {
      area.querySelector("#avatar-settings")?.scrollIntoView?.({ block: "start" });
      return;
    }
    area.scrollTop = area.querySelector(".discovery-explore") ? scrollOnEntry.current : 0;
  }, [location.pathname, location.hash]);
  const journeyProps:JourneyPageProps = {
    onAskAssistant: context => assistant?.openAssistant({...context, returnTo:location.pathname+location.search}),
    onRoute: context => { if(context.tripId && context.activityId) navigate(`/trips/${context.tripId}/route/${context.activityId}?${new URLSearchParams({...context.fromActivityId?{fromActivityId:context.fromActivityId}:{},returnTo:context.returnTo})}`); }
  };
  const [assistantEntryError, setAssistantEntryError] = useState("");
  async function askOnPage() {
    setAssistantEntryError("");
    if (!assistant) { account?.requireLogin("登录后可与旅行助手对话。"); return; }
    const tripId = location.pathname.match(/^\/(?:trips|arrangements)\/([^/]+)/)?.[1];
    const draftId = location.pathname.match(/^\/drafts\/([^/]+)/)?.[1];
    if (tripId) {
      const saved=readScene<{day?:string}>(`trip.${tripId}.scene`,{});
      const days=assistant.arrangement?.trip.id===tripId?assistant.arrangement.days:[];
      const linkedDay = new URLSearchParams(location.search).get("day");
      const chosen=days.find(d=>d.id===linkedDay)||days.find(d=>d.id===saved.day)||days.find(d=>d.date===new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date()))||days[0];
      assistant.openAssistant({
        tripId,
        tripTitle:assistant.arrangement?.trip.id===tripId?assistant.arrangement.trip.title:undefined,
        selectedDayId:chosen?.id,selectedDayDate:chosen?.date,
        returnTo: location.pathname + location.search,
      });
      return;
    }
    if (draftId && draftId !== "new") {
      try {
        const response = await apiFetch(
          `/api/v1/drafts/${encodeURIComponent(draftId)}`,
        );
        if (!response.ok) throw Error("暂时无法读取这份草稿，请在草稿中重试。");
        const draft = await response.json();
        assistant.openAssistant({
          draftContext: {
            draftId: draft.id,
            version: draft.version,
            city: draft.city,
          },
          returnTo: location.pathname,
        });
      } catch (e) {
        setAssistantEntryError(message(e));
      }
      return;
    }
    const placeId = location.pathname.match(/^\/places\/([^/]+)/)?.[1];
    if (placeId) {
      try {
        const place = await repository.detail(placeId);
        assistant.openAssistant({
          place,
          routeReference: location.pathname.endsWith("/route")
            ? scene.routes[placeId]?.result?.reference_id : undefined,
          returnTo: location.pathname + location.search,
        });
      } catch (e) {
        setAssistantEntryError(message(e));
      }
      return;
    }
    assistant.openAssistant();
  }
  return (
    <div className={`rxp-shell discovery-shell v6-shell${assistant?.isOpen && !fullAssistantPage ? " assistant-is-open" : ""}${fullAssistantPage ? " assistant-full-page" : ""}${nearbyMapPage ? " v6-explore" : ""}${/^\/(discover|admin\/community)(\/|$)/.test(location.pathname) ? " v6-community" : ""}`}>
      <WorkspaceNavigation avatar={avatar.value} />
      {!fullAssistantPage && <WorkspaceTopbar avatar={avatar.value} onAsk={() => void askOnPage()} />}
      <div className="v6-outlet" ref={outlet}>
        <WorkspaceAvatar value={avatar.value}>
          {assistantEntryError && (
            <p role="alert" className="discovery-entry-error">
              {assistantEntryError}
            </p>
          )}
          {fullAssistantPage && <InterestWelcome/>}
          <Routes>
            <Route path="/" element={new URLSearchParams(location.search).has('city') ? <Navigate to={`/explore${location.search}`} replace /> : assistant ? <AssistantPage /> : <GuestHome />} />
            <Route path="/arrangements" element={<Navigate to="/trips" replace />} />
            <Route path="/arrangements/:tripId" element={<PrivatePage><ArrangementRedirect /></PrivatePage>} />
            <Route path="/explore" element={nearbyMapPage ? <NearbyPage /> : <Discover />} />
            <Route path="/explore/search" element={<Discover />} />
            <Route path="/discover" element={<CommunityPage />} />
            <Route path="/discover/share" element={<PrivatePage><SharePage /></PrivatePage>} />
            <Route path="/discover/me" element={<PrivatePage><CommunityCenter /></PrivatePage>} />
            <Route path="/discover/:postId" element={<PostDetail />} />
            <Route path="/discover/:postId/import" element={<PrivatePage><ImportPage /></PrivatePage>} />
            <Route path="/discover/:postId/edit" element={<PrivatePage><CommunityEditPage /></PrivatePage>} />
            <Route path="/admin/community" element={<PrivatePage><Suspense fallback={<p role="status">正在打开社区管理后台…</p>}>
              <CommunityAdminPage />
            </Suspense></PrivatePage>} />
            <Route path="/nearby" element={<NearbyPage />} />
            <Route path="/preferences" element={<PrivatePage><PreferencesPage avatar={avatar} /></PrivatePage>} />
            <Route path="/trips" element={<PrivatePage><JourneysPage /></PrivatePage>} />
            <Route path="/drafts" element={<PrivatePage><JourneysPage /></PrivatePage>} />
            <Route path="/drafts/new" element={<PrivatePage><JourneysPage /></PrivatePage>} />
            <Route path="/drafts/:draftId" element={<PrivatePage><JourneyDraftPage {...journeyProps} /></PrivatePage>} />
            <Route path="/trips/:tripId/route/:activityId" element={<PrivatePage><JourneyRoutePage /></PrivatePage>} />
            <Route path="/trips/:tripId" element={<PrivatePage><JourneyPage {...journeyProps} /></PrivatePage>} />
            <Route path="/trips/:tripId/planner" element={<PrivatePage><JourneyPage {...journeyProps} /></PrivatePage>} />
            <Route path="/favorites" element={<PrivatePage><Favorites /></PrivatePage>} />
            <Route path="/places/:placeId" element={<Place />} />
            <Route path="/places/:placeId/map" element={<Place map />} />
            <Route path="/places/:placeId/route" element={<Directions />} />
            <Route path="/assistant" element={assistant ? <AssistantPage /> : <GuestHome />} />
            <Route path="/example" element={<ExampleJourney />} />
            <Route
              path="*"
              element={
                <main className="rxp-page">
                  <State title="这个页面暂未开放">
                    继续探索城市、地点与路线。<Link to="/explore">回到探索</Link>
                  </State>
                </main>
              }
            />
          </Routes>
        </WorkspaceAvatar>
      </div>
    </div>
  );
}
function PreferencesPage({ avatar }: { avatar: ReturnType<typeof useWorkspaceAvatar> }) {
  const navigate = useNavigate();
  const { state } = useLocation();
  const returnTo = typeof state?.preferencesReturnTo === "string" && /^\/(?:explore(?:\/search)?|nearby)(?:\?|$)/.test(state.preferencesReturnTo)
    ? state.preferencesReturnTo : undefined;
  return (
    <main className="rxp-page v6-preferences">
      <div className="v6-page-heading">
        <h1>旅行偏好</h1>
        <p>记录喜欢的体验，调整探索页优先显示的地点。</p>
      </div>
      <PreferencePanel saveLabel={returnTo ? "保存并更新探索" : "保存偏好"}
        onSaved={returnTo ? () => navigate(returnTo, { state: state.preferencesReturnState }) : undefined} />
      <AvatarSettings avatar={avatar} />
    </main>
  );
}
function ArrangementRedirect() {
  const { tripId } = useParams();
  return <Navigate to={`/trips/${tripId}`} replace />;
}
function Back({ to, label = "返回探索" }: { to: string; label?: string }) {
  return (
    <div className="discovery-back">
      <Link className="rxp-back-link" to={to}>
        <ArrowLeft size={16} />
        {label}
      </Link>
    </div>
  );
}
function State({
  title,
  children,
  busy = false,
  error = false,
}: {
  title: string;
  children?: ReactNode;
  busy?: boolean;
  error?: boolean;
}) {
  return (
    <div
      className={`discovery-state ${error ? "error" : ""}`}
      role={error ? "alert" : "status"}
    >
      {busy ? <span className="rxp-spinner" /> : <Compass size={27} />}
      <h2>{title}</h2>
      <div>{children}</div>
    </div>
  );
}
function Discover() {
  const { scene, update, remember } = useScene();
  const { filters, change: changeFilter, error: preferenceError, ready: preferencesReady, signature: preferenceKey } = useDiscoveryFilters();
  const [loadingMore, setLoadingMore] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const request = useRef(0);
  const content = useRef<HTMLElement>(null);
  const location = useLocation();
  const navigate = useNavigate();
  const assistant = useOptionalTravelAssistant();
  const account = useAccount();
  useEffect(() => {
    return () => {
      request.current++;
    };
  }, []);
  async function search(category = scene.category, override?: string) {
    const input = (override ?? scene.input).trim();
    if (!input) {
      setError("输入想去的城市，或地点名称。");
      return;
    }
    const id = ++request.current;
    setBusy(true);
    setLoadingMore(false);
    setError("");
    update({ results: undefined, selected: undefined, scroll: 0 });
    try {
      let city = scene.region.trim();
      let query = input;
      {
        const response = await apiFetch(
          `/api/v1/locations/cities?${new URLSearchParams({ keyword: input })}`,
        );
        if (!response.ok) throw Error("城市查询暂不可用，请稍后重试。");
        const cities = (await response.json()) as { name: string }[];
        const exact = cities.find(
          (c) => c.name.replace(/市$/, "") === input.replace(/市$/, ""),
        );
        if (exact) {
          city = exact.name;
          query = "";
        } else if (!city)
          throw Error(
            "查找具体地点时，请在“所在城市”中补充搜索范围；城市搜索请使用城市全名。",
          );
      }
      // Validate a manually entered region before handing it to the strict-city POI provider.
      // An unknown city string must not silently turn into a provider default city.
      if (city === scene.region.trim() && query) {
        const response = await apiFetch(
          `/api/v1/locations/cities?${new URLSearchParams({ keyword: city })}`,
        );
        if (!response.ok) throw Error("城市查询暂不可用，请稍后重试。");
        const regions = (await response.json()) as { name: string }[];
        const exact = regions.find(
          (c) => c.name.replace(/市$/, "") === city.replace(/市$/, ""),
        );
        if (!exact) throw Error("没有确认这个城市，请检查所在城市名称后重试。");
        city = exact.name;
      }
      if (input.replace(/市$/, "") === city.replace(/市$/, "")) query = "";
      const result = await repository.discover({ city, q: query, category }, asDiscoveryFilters(filters));
      if (id !== request.current) return;
      result.items.forEach(remember);
      update({
        city,
        query,
        results: result,
        appliedFilters: asDiscoveryFilters(filters),
        appliedPreferenceSignature: preferenceKey,
        category,
        input,
        region: city,
        maps: { ...scene.maps, search: undefined },
      });
      navigate(`/explore?${new URLSearchParams({ city, q: query, category })}`, {
        replace: true,
      });
    } catch (e) {
      if (id === request.current) setError(message(e));
    } finally {
      if (id === request.current) setBusy(false);
    }
  }
  useEffect(() => {
    if (!preferencesReady) return;
    const params = new URLSearchParams(location.search);
    const city = params.get("city");
    if (!city) return;
    const query = params.get("q") || "";
    const value = params.get("category");
    const category =
      value === "food" || value === "hotel" || value === "sight"
        ? value
        : "all";
    if (
      scene.results &&
      scene.city === city &&
      scene.query === query &&
      scene.category === category &&
      scene.appliedPreferenceSignature === preferenceKey
    )
      return;
    const controller = new AbortController();
    const id = ++request.current;
    setLoadingMore(false);
    update({
      input: query || city,
      region: city,
      city,
      query,
      category,
      results: undefined,
    });
    setBusy(true);
    setError("");
    void repository
      .discover({ city, q: query, category }, asDiscoveryFilters(filters), controller.signal)
      .then((results) => {
        if (!controller.signal.aborted && id === request.current) update({ results, appliedFilters: asDiscoveryFilters(filters), appliedPreferenceSignature: preferenceKey });
      })
      .catch((e) => {
        if (!controller.signal.aborted && id === request.current) setError(message(e));
      })
      .finally(() => {
        if (!controller.signal.aborted && id === request.current) setBusy(false);
      });
    return () => { controller.abort(); if (id === request.current) request.current++; };
  }, [location.search, preferencesReady, preferenceKey]);
  async function loadMore() {
    if (!scene.results?.has_more) return;
    const id = ++request.current;
    setLoadingMore(true); setError("");
    try {
      const result = await repository.discover({ city: scene.city, q: scene.query, category: scene.category, page: (scene.results.page ?? 1) + 1 }, scene.appliedFilters ?? asDiscoveryFilters(filters));
      if (id !== request.current) return;
      result.items.forEach(remember);
      update({ results: { ...result, items: [...new globalThis.Map([...scene.results.items, ...result.items].map(p => [p.id, p])).values()] } });
    } catch (e) { if (id === request.current) setError(message(e)); }
    finally { if (id === request.current) setLoadingMore(false); }
  }
  const leave = () =>
    update({
      scroll: content.current?.closest(".v6-outlet")?.scrollTop ?? 0,
      returnTo: location.pathname + location.search,
    });
  return (
    <main className="rxp-page discovery-explore" ref={content}>
      <div className="v6-page-heading">
        <h1>{scene.city ? `${scene.city}地点搜索` : "搜索地点"}</h1>
      </div>
      <form
        className="discovery-search"
        onSubmit={(e) => {
          e.preventDefault();
          void search();
        }}
      >
        <label>
          <span>想去哪儿？</span>
          <div>
            <Search size={20} />
            <input
              aria-label="城市或地点"
              value={scene.input}
              onChange={(e) => update({ input: e.target.value })}
              placeholder="输入城市，或具体地点名称"
              maxLength={100}
            />
          </div>
        </label>
        <label className="discovery-region">
          <span>
            所在城市 <small>查具体地点时填写</small>
          </span>
          <input
            aria-label="所在城市"
            value={scene.region}
            onChange={(e) => update({ region: e.target.value })}
            placeholder="城市名称"
            maxLength={100}
          />
        </label>
        <button className="rxp-primary-action" disabled={busy || !preferencesReady}>
          <Search size={17} />
          {busy ? "正在寻找…" : "搜索"}
        </button>
      </form>
      <div className="discovery-filter-panel">
        <label>最低评分<select aria-label="探索最低评分" value={filters.min_rating ?? ""} onChange={e => changeFilter({ min_rating: e.target.value ? Number(e.target.value) : null })}><option value="">不限</option>{[3,3.5,4,4.5].map(v => <option key={v} value={v}>{v}分</option>)}</select></label>
        <label>餐饮人均上限<select aria-label="探索餐饮人均上限" value={filters.max_food_price_yuan ?? ""} onChange={e => changeFilter({ max_food_price_yuan: e.target.value ? Number(e.target.value) : null })}><option value="">不限</option>{[30,50,100,200,500].map(v => <option key={v} value={v}>¥{v}</option>)}</select></label>
        <label><input type="checkbox" checked={filters.include_unknown} onChange={e => changeFilter({ include_unknown: e.target.checked })}/>保留评分或消费未知地点</label>
        <label><input type="checkbox" checked={filters.use_preferences} onChange={e => changeFilter({ use_preferences: e.target.checked })}/>按已保存兴趣排序</label>
        <Link to="/preferences" state={{ preferencesReturnTo: location.pathname + location.search, preferencesReturnState: location.state }}>编辑兴趣偏好</Link>
        <Link to="/nearby" state={{ city: scene.city || scene.region, place: scene.results?.items.find(p => p.id === scene.selected) }}>探索附近 →</Link>
      </div>
      <p className="discovery-note">筛选会保存并自动更新当前结果，与附近共用。默认浏览景点与美食，找住宿请选择“住宿”。</p>
      {preferenceError && <p role="alert">{preferenceError}</p>}
      <div className="discovery-tools">
        <div className="discovery-categories">
          {categories.map(([value, label, Icon]) => (
            <button
              type="button"
              key={value}
              className={scene.category === value ? "active" : ""}
              disabled={busy}
              onClick={() => {
                update({ category: value });
                if (scene.input.trim()) void search(value);
              }}
            >
              <Icon size={16} />
              {label}
            </button>
          ))}
        </div>
        {scene.results?.items.length ? (
          <div>
            <button
              aria-pressed={scene.view === "list"}
              onClick={() => update({ view: "list" })}
            >
              <List size={16} />
              列表
            </button>
            <button
              aria-pressed={scene.view === "map"}
              onClick={() => update({ view: "map" })}
            >
              <Map size={16} />
              地图
            </button>
          </div>
        ) : null}
      </div>
      {error && <State error title="暂时没能完成搜索"><p>{error}</p><button onClick={() => scene.results?.has_more ? void loadMore() : void search()}>重试</button></State>}
      {error && !scene.results ? null : busy ? (
        <State busy title="正在查询真实地点">
          <p>正在获取地点信息，请稍候。</p>
        </State>
      ) : !scene.results ? (
        <State title="下一站，由你决定">
          <p>从城市名称开始，也可以搜索具体地点并填写所在城市。</p>
          <p>你尚未提供位置。自由探索不需要定位权限。</p>
        </State>
      ) : (
        <section>
          <div className="discovery-results-title">
            <div>
              <span className="rxp-eyebrow">你的探索</span>
              <h2>
                {scene.query || scene.city}{" "}
                <small>{scene.results.items.length} 个地点</small>
              </h2>
            </div>
            <button
              onClick={() => {
                if (!assistant) { account?.requireLogin("登录后可与旅行助手聊聊这个目的地。"); return; }
                assistant.openAssistant({
                  prompt: `我想了解${scene.city}${scene.query ? "的" + scene.query : ""}，请帮我介绍值得探索的方向。`,
                  city: scene.city,
                });
              }}
            >
              <Sparkles size={16} />
              聊聊{scene.city}
            </button>
          </div>
          <p className="discovery-note">
            已展示 {scene.results.items.length} 个地点，浏览至第 {scene.results.page ?? 1} 批。筛选和偏好排序针对已返回地点，并非全城总排名；供应商总量{scene.results.total == null ? "未知" : `约${scene.results.total}条（筛选前，可能重复）`}。
          </p>
          {!scene.results.items.length ? (
            <State title="没有找到匹配的地点">
              <p>{scene.results.returned_count ? "本批地点未匹配已选筛选条件。" : "当前查询未返回地点。"}{scene.results.has_more ? "可以继续浏览下一批，或放宽筛选。" : "试试更具体的名称，或更换城市和类别。"}</p>
            </State>
          ) : scene.view === "list" ? (
            <div className="discovery-grid">
              {scene.results.items.map((p) => (
                <Card key={p.id} place={p} onOpen={leave} />
              ))}
            </div>
          ) : (
            <div className="discovery-map-results">
              <div>
                <ExploreMap
                  center={scene.results.items[0].location}
                  points={scene.results.items.map((p) => ({
                    point: p.location,
                    label: p.name,
                    id: p.id,
                  }))}
                  selectedId={scene.selected}
                  onSelect={(id) => update({ selected: id })}
                  savedView={scene.maps.search}
                  onViewChange={(view) =>
                    update({ maps: { ...scene.maps, search: view } })
                  }
                />
                {scene.selected && (
                  <Card
                    place={
                      scene.results.items.find(
                        (p) => p.id === scene.selected,
                      ) ?? scene.results.items[0]
                    }
                    onOpen={leave}
                  />
                )}
              </div>
              <div className="discovery-map-list">
                {scene.results.items.map((p) => (
                  <button
                    key={p.id}
                    className={p.id === scene.selected ? "active" : ""}
                    onClick={() => update({ selected: p.id })}
                  >
                    <MapPin size={16} />
                    <span>
                      <strong>{p.name}</strong>
                      <small>{p.address || p.city}</small>
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}
          {scene.results.has_more ? <button className="rxp-secondary-action" disabled={loadingMore || busy} onClick={() => void loadMore()}>{loadingMore ? "正在读取下一批…" : "继续浏览"}</button> : <p className="discovery-note">本次查询已浏览完毕。</p>}
        </section>
      )}
    </main>
  );
}
function Card({
  place: p,
  onOpen,
}: {
  place: ExplorePlace;
  onOpen?: () => void;
}) {
  const { remember } = useScene();
  return (
    <article className="discovery-card">
      <PlaceCover photos={p.photos} to={`/places/${p.id}`} onOpen={() => { remember(p); onOpen?.(); }} />
      <Link
        to={`/places/${p.id}`}
        onClick={() => {
          remember(p);
          onOpen?.();
        }}
      >
        <div className="discovery-card-icon">
          {p.category === "food" ? (
            <Utensils />
          ) : p.category === "hotel" ? (
            <Hotel />
          ) : (
            <MapPin />
          )}
          <span>
            {p.category === "food"
              ? "餐饮"
              : p.category === "hotel"
                ? "住宿"
                : p.category === "sight"
                  ? "景点"
                  : "地点"}
          </span>
          <ArrowRight size={17} />
        </div>
        <h3>{p.name}</h3>
        <p>
          <MapPin size={14} />
          {p.city} · {p.address || "地址暂缺"}
        </p>
        <div className="discovery-facts">
          <span>
            <Star size={14} />
            {p.rating == null ? "评分暂无" : p.rating.toFixed(1)}
          </span>
          <span>
            {p.reference_cost_yuan == null
              ? "参考消费暂无"
              : `约 ¥${p.reference_cost_yuan}/人`}
          </span>
        </div>
        {p.district && <p>区域：{p.district}</p>}
        {p.distance_meters != null && <p>距搜索中心直线约{distance(p.distance_meters)}</p>}
        {!!p.recommendation_reasons?.length && <ul className="discovery-reasons">{p.recommendation_reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>}
      </Link>
      <footer>
        高德地点信息 <span>查看详情 →</span>
      </footer>
    </article>
  );
}
function usePlace() {
  const { placeId = "" } = useParams();
  const { places, remember } = useScene();
  const [place, setPlace] = useState<ExplorePlace | undefined>(places[placeId]);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    setPlace(places[placeId]);
    setError("");
    repository
      .detail(placeId)
      .then((p) => {
        if (active) {
          setPlace(p);
          remember(p);
        }
      })
      .catch((e) => {
        if (active) setError(message(e));
      });
    return () => {
      active = false;
    };
  }, [placeId]);
  return { place, error };
}
function Place({ map = false }: { map?: boolean }) {
  const from = (useLocation().state as { from?: string } | null)?.from;
  const { place: p, error } = usePlace();
  const { scene, update } = useScene();
  const assistant = useOptionalTravelAssistant();
  const account = useAccount();
  const guest = !!account && !account.state?.user;
  const [favorite, setFavorite] = useState<boolean | null>(null);
  const resumedSave = useRef<{ placeId: string; result: Promise<{ is_favorite: boolean }> } | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  useEffect(() => {
    if (!p || guest) return;
    let active = true;
    if (account?.takeFavorite(p.id)) resumedSave.current = { placeId: p.id, result: repository.favorite(p.id, true).then(() => ({ is_favorite: true })) };
    setFavorite(null);
    const load = resumedSave.current?.placeId === p.id ? resumedSave.current.result : apiFetch(`/api/v1/me/favorites/${encodeURIComponent(p.id)}`)
      .then(async (r) => {
        if (!r.ok) throw Error("收藏状态暂时无法读取");
        return r.json();
      });
    load.then((s) => {
        if (active) setFavorite(s.is_favorite);
      })
      .catch((e) => {
        if (active) {
          setSaveError(message(e));
          if (resumedSave.current?.placeId === p.id) {
            resumedSave.current = null;
            setFavorite(false);
          }
        }
      });
    return () => {
      active = false;
    };
    // Account changes remount the entire workspace. The pending favorite is claimed once.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [p?.id, guest]);
  async function toggle() {
    if (!p) return;
    if (guest) { account?.requireLogin("登录后即可收藏这个地点。", { favorite: p.id }); return; }
    if (favorite === null) return;
    setSaving(true);
    setSaveError("");
    try {
      await repository.favorite(p.id, !favorite);
      setFavorite(!favorite);
    } catch (e) {
      setSaveError(message(e));
    } finally {
      setSaving(false);
    }
  }
  return (
    <main className="rxp-page discovery-detail">
      <Back
        to={from || scene.returnTo}
        label={
          from === "/assistant"
            ? "返回对话"
            : from === "/nearby"
              ? "返回附近发现"
              : from?.startsWith("/drafts/")
                ? "返回草稿"
                : scene.returnTo === "/favorites"
                  ? "返回收藏"
                  : "返回探索"
        }
      />
      {error && (
        <State error title="地点信息读取失败">
          <p>{error}</p>
        </State>
      )}
      {!p && !error && <State busy title="正在读取地点" />}
      {p && (
        <>
          <div className="discovery-detail-heading">
            <span className="rxp-eyebrow">{p.city} · 高德地点信息</span>
            <h1>{p.name}</h1>
            <p>
              <MapPin size={17} />
              {p.address || "地址暂无"}
            </p>
          </div>
          <div className="discovery-detail-grid">
            <section>
              <PlaceGallery key={p.id} photos={p.photos} name={p.name} />
              <div className="discovery-detail-actions">
                <button
                  onClick={() => void toggle()}
                  disabled={saving || (!guest && favorite === null)}
                >
                  <Heart size={17} fill={favorite ? "currentColor" : "none"} />
                  {saving ? "保存中…" : favorite ? "已收藏" : "收藏地点"}
                </button>
                <Link to={`/places/${p.id}/map`} state={{ from }}>
                  <Map size={17} />
                  查看地图
                </Link>
                <Link to="/nearby" state={{ city: p.city, place: p }}>探索附近</Link>
                <Link
                  className="primary"
                  to={`/places/${p.id}/route`}
                  state={{ from }}
                >
                  <Navigation size={17} />
                  怎么去
                </Link>
                <button onClick={() => {
                  if (!assistant) { account?.requireLogin("登录后可向旅行助手询问这个地点。"); return; }
                  assistant.openAssistant({ place: p, routeReference: scene.routes[p.id]?.result?.reference_id });
                }}>
                  <Sparkles size={17} />
                  问问 AI
                </button>
              </div>
              {saveError && <p role="alert">{saveError}</p>}
              <div className="discovery-information">
                <h2>了解这个地方</h2>
                {!p.experience && <p>地点简介：暂无已核实介绍。适合兴趣：暂无已核实主题。</p>}
                <p>建议停留：未知。请结合开放安排和个人节奏确认。</p>
                {p.district && <p>所在区域：{p.district}</p>}
                {p.experience && <section aria-label="核实的游览主题">
                  <p>{p.experience.summary}</p>
                  <p>适合兴趣：{p.experience.attributes.join(" · ") || "未知"}</p>
                  <details><summary>依据与仍需确认的信息</summary>
                    <p>{p.experience.scope}</p>
                    <p>出发前仍需确认：{p.experience.unknown.join("、")}。</p>
                    <a href={p.experience.source_url} target="_blank" rel="noreferrer">{p.experience.source_title} <ExternalLink size={14} /></a>
                    <small>核对于 {new Date(p.experience.reviewed_at).toLocaleDateString("zh-CN")}</small>
                  </details>
                </section>}
                <div className="discovery-facts">
                  <span>
                    <Star size={18} />
                    {p.rating == null ? "暂无评分" : `${p.rating} / 5`}
                  </span>
                  <span>
                    {p.reference_cost_yuan == null
                      ? "暂无参考消费"
                      : `参考消费 ¥${p.reference_cost_yuan}/人`}
                  </span>
                </div>
                <p>
                  {p.description
                    ? p.description
                        .replaceAll(";", " · ")
                        .replaceAll("|", " / ")
                    : "暂无可核实的详细介绍。"}
                </p>
                <p>
                  开放时间、门票、预约及实时营业状态暂无可靠信息，出发前请向地点确认。
                </p>
                <a href={p.source_url} target="_blank" rel="noreferrer">
                  查看高德原始信息 <ExternalLink size={14} />
                </a>
                <a href={`https://www.bing.com/search?${new URLSearchParams({ q: `${p.city} ${p.name} 官方 开放时间 预约` })}`} target="_blank" rel="noreferrer">搜索官方公告与预约入口 <ExternalLink size={14} /></a>
                <small>
                  查询时间：{new Date(p.retrieved_at).toLocaleString("zh-CN")}
                  。参考消费不代表当前报价。
                </small>
              </div>
            </section>
            <section>
              {map ? (
                <ExploreMap
                  center={p.location}
                  points={[{ point: p.location, label: p.name, id: p.id }]}
                  savedView={scene.maps[p.id]}
                  onViewChange={(view) =>
                    update({ maps: { ...scene.maps, [p.id]: view } })
                  }
                />
              ) : (
                <div className="discovery-place-visual">
                  <MapPin size={45} strokeWidth={1} />
                  <span>{p.city}</span>
                  <small>{p.photos.length ? '查看地点位置' : '暂无已核实的授权照片'}</small>
                  <Link to={`/places/${p.id}/map`} state={{ from }}>
                    在地图上看看 <ArrowRight size={15} />
                  </Link>
                </div>
              )}
            </section>
          </div>
        </>
      )}
    </main>
  );
}
function Directions() {
  const from = (useLocation().state as { from?: string } | null)?.from;
  const { place: p, error } = usePlace();
  const { scene, update } = useScene();
  const { placeId = "" } = useParams();
  const params = new URLSearchParams(useLocation().search);
  const route: RouteState = scene.routes[placeId] ?? {
    originName: "",
    query: "",
    mode: params.get("mode") === "transit" ? "transit" : params.get("mode") === "driving" ? "driving" : "walk",
  };
  const [candidates, setCandidates] = useState<ExplorePlace[]>([]);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  const [searching, setSearching] = useState(false);
  const latest = useRef(route);
  latest.current = route;
  function change(patch: Partial<RouteState>) {
    update({
      routes: { ...scene.routes, [placeId]: { ...latest.current, ...patch } },
    });
  }
  useEffect(() => {
    const origin = params.get("origin_place_id");
    if (origin && !route.origin)
      void repository
        .detail(origin)
        .then((o) => change({ origin: o.location, originName: o.name }))
        .catch((e) => setFailure(message(e)));
  }, [placeId]);
  async function find() {
    if (!p) return;
    setSearching(true);
    setFailure("");
    try {
      const result = await repository.search({
        city: p.city,
        q: route.query,
        category: "all",
      });
      setCandidates(result.items);
      if (!result.items.length) setFailure("没有找到起点，试试更具体的名称。");
    } catch (e) {
      setFailure(message(e));
    } finally {
      setSearching(false);
    }
  }
  async function calculate() {
    if (!p || !route.origin) return;
    setBusy(true);
    setFailure("");
    try {
      const result = await repository.route(p.id, route.origin, route.mode);
      const current = latest.current;
      if (
        current.mode === route.mode &&
        current.origin?.longitude === route.origin.longitude &&
        current.origin?.latitude === route.origin.latitude
      )
        change({ result });
    } catch (e) {
      setFailure(message(e));
    } finally {
      setBusy(false);
    }
  }
  const origin = (point: ExplorePoint, name: string) =>
    change({ origin: point, originName: name, result: undefined });
  return (
    <main className="rxp-page discovery-route">
      <div className="discovery-back">
        <Link
          className="rxp-back-link"
          to={`/places/${placeId}`}
          state={{ from }}
        >
          <ArrowLeft size={16} />
          返回地点
        </Link>
      </div>
      {error && (
        <State error title="地点读取失败">
          {error}
        </State>
      )}
      {!p && !error && <State busy title="正在准备路线" />}
      {p && (
        <>
          <span className="rxp-eyebrow">从这里出发</span>
          <h1>
            怎么去 <em>{p.name}</em>
          </h1>
          <div className="discovery-route-grid">
            <section className="discovery-route-controls">
              <h2>从哪里出发？</h2>
              <p>搜索{p.city}的地点，或点击地图选择起点。</p>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  void find();
                }}
              >
                <input
                  aria-label="路线起点"
                  placeholder="输入车站、酒店或地点名称"
                  value={route.query}
                  onChange={(e) => change({ query: e.target.value })}
                />
                <button disabled={searching || !route.query.trim()}>
                  {searching ? "查找中…" : "查找起点"}
                </button>
              </form>
              <div className="discovery-origin-results">
                {candidates.map((c) => (
                  <button
                    key={c.id}
                    onClick={() => {
                      origin(c.location, c.name);
                      setCandidates([]);
                    }}
                  >
                    {c.name}
                    <small>{c.address}</small>
                  </button>
                ))}
              </div>
              {route.origin && (
                <p className="discovery-origin">
                  <Check size={16} />
                  {route.originName}
                </p>
              )}
              <label>
                出行方式
                <select
                  aria-label="出行方式"
                  value={route.mode}
                  onChange={(e) =>
                    change({
                      mode: e.target.value as RouteState["mode"],
                      result: undefined,
                    })
                  }
                >
                  <option value="walk">步行</option>
                  <option value="driving">驾车</option>
                  <option value="transit">公交 / 地铁</option>
                </select>
              </label>
              <button
                className="rxp-primary-action"
                disabled={!route.origin || busy}
                onClick={() => void calculate()}
              >
                <Navigation size={17} />
                {busy ? "正在查询…" : "查询路线"}
              </button>
              {failure && <p role="alert">{failure}</p>}
              {route.result && (
                <div className="discovery-route-summary" role="status">
                  <h2>到 {p.name}</h2>
                  <strong>
                    {distance(route.result.distance_meters)} · 约
                    {Math.ceil(route.result.duration_seconds / 60)}分钟
                  </strong>
                  <p>
                    {route.originName} → {p.name}
                  </p>
                  <a
                    href={route.result.external_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    打开高德出发 <ExternalLink size={15} />
                  </a>
                  <small>高德路线估计 · 非实时导航</small>
                  {route.result.transit_steps?.length ? <ol>{route.result.transit_steps.map((step,index)=><li key={index}>{step}</li>)}</ol> : null}
                </div>
              )}
            </section>
            <ExploreMap
              center={p.location}
              points={[
                ...(route.origin
                  ? [{ point: route.origin, label: route.originName }]
                  : []),
                { point: p.location, label: p.name },
              ]}
              path={route.result?.path}
              pickMode
              onPickPoint={(point) => origin(point, "地图选定起点")}
              savedView={scene.maps[`route:${p.id}`]}
              onViewChange={(view) =>
                update({ maps: { ...scene.maps, [`route:${p.id}`]: view } })
              }
            />
          </div>
        </>
      )}
    </main>
  );
}
function Favorites() {
  const [places, setPlaces] = useState<ExplorePlace[]>();
  const [error, setError] = useState("");
  const [city, setCity] = useState("");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const assistant = useTravelAssistant();
  const { update } = useScene();
  useEffect(() => {
    const controller = new AbortController();
    repository
      .favorites(controller.signal)
      .then((r) => setPlaces(r.items))
      .catch((e) => {
        if (!controller.signal.aborted) setError(message(e));
      });
    return () => controller.abort();
  }, []);
  const visible = places?.filter(p => (!city || p.city === city) && `${p.name} ${p.city} ${p.address}`.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase())) ?? [];
  // A filter change bounds the explicit selection to the currently visible set.
  const chosen = visible.filter(p => selected.includes(p.id));
  return (
    <main className="rxp-page v6-favorites">
      <div className="v6-page-heading">
        <h1>我的收藏</h1>
        <p>从收藏里选几个想去的地方，交给 AI 一起讨论。</p>
      </div>
      {!!places?.length && <div className="discovery-filter-panel">
        <label>城市<select aria-label="收藏城市" value={city} onChange={e => { setCity(e.target.value); setSelected([]); }}><option value="">全部城市</option>{[...new Set(places.map(p => p.city))].filter(Boolean).map(c => <option key={c}>{c}</option>)}</select></label>
        <label>搜索收藏<input aria-label="搜索收藏" placeholder="地点、城市或地址" value={query} onChange={e => { setQuery(e.target.value); setSelected([]); }}/></label>
        <span>{visible.length} 个收藏 · 已选 {chosen.length}/8</span>
        <button disabled={!chosen.length} onClick={() => assistant.openAssistant({ places: chosen, sendImmediately: true, city: city || (new Set(chosen.map(p => p.city)).size === 1 ? chosen[0].city : undefined), returnTo: "/favorites", prompt: `请仅以我选中的${chosen.length}个收藏地点作为候选，帮我讨论如何安排：${chosen.map(p => `${p.city}的${p.name}`).join("、")}。先确认日期和交通，不要扩展为全部收藏，也不要直接保存。` })}>用选中地点筹划</button>
      </div>}
      {error ? (
        <State error title="收藏暂时无法读取">
          {error}
        </State>
      ) : !places ? (
        <State busy title="正在读取收藏" />
      ) : places.length ? (
        <div className="discovery-grid">
          {!visible.length && <State title="没有匹配的收藏">换个城市或搜索词试试。</State>}
          {visible.map((p) => (
            <div key={p.id} className="discovery-favorite-item">
            <label className="discovery-favorite-select"><input type="checkbox" aria-label={`选择${p.name}`} checked={selected.includes(p.id)} disabled={!selected.includes(p.id) && chosen.length >= 8} onChange={e => setSelected(ids => e.target.checked ? [...ids, p.id] : ids.filter(id => id !== p.id))}/></label>
            <Card
              key={p.id}
              place={p}
              onOpen={() => update({ returnTo: "/favorites" })}
            />
            </div>
          ))}
        </div>
      ) : (
        <State title="还没有收藏地点">
          <p>浏览地点时点一下收藏，下次在这里找到它。</p>
          <Link to="/explore">
            去探索 <ArrowRight size={15} />
          </Link>
        </State>
      )}
    </main>
  );
}
function message(e: unknown) {
  return e instanceof Error ? e.message : "服务暂不可用，请稍后重试。";
}
function distance(m: number) {
  return m >= 1000 ? `${(m / 1000).toFixed(1)}公里` : `${Math.round(m)}米`;
}
