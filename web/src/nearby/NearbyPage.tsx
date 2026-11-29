import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ArrowRight, LocateFixed, MapPin, Search, SlidersHorizontal, Sparkles, X } from "lucide-react";
import { PlaceContentRepository } from "../data/placeContentRepository";
import { PlacePreviewDialog } from "../components/PlacePreviewDialog";
import type { ExploreCategory, ExplorePlace, ExplorePoint } from "../domain/explore";
import { useScene } from "../discovery/scene";
import { asDiscoveryFilters, useDiscoveryFilters } from "../product/discoveryPreferences";
import { ExploreMap } from "../product/ExploreMap";
import { useOptionalTravelAssistant } from "../product/TravelAssistant";
import { useAccount } from "../auth/AccountProvider";
import { accountsEnabled } from "../auth/runtime";
import { CityChooser } from "./CityChooser";
import { cityByName, cityPoint, citySuggestions, defaultCity, locateCity } from "./citySearch";
import { distanceLabel, distanceMeters, inferNearbyCategory, useNearbyState, wgs84ToGcj02, type NearbyQuery, type NearbyState } from "./state";
import "./nearby.css";

const repository = new PlaceContentRepository();
type PlaceKind = ExploreCategory | "park";
const kinds: [PlaceKind, string][] = [["all", "全部"], ["food", "餐饮"], ["sight", "景点"], ["hotel", "住宿"], ["park", "公园"]];
const labels = { food: "餐饮", sight: "景点", hotel: "住宿", other: "地点" };
const problem = (error: unknown) => error instanceof Error ? error.message : "服务暂不可用，请稍后重试。";

function matchesSearch(place: ExplorePlace, search: NearbyQuery) {
  const park = place.description?.split(";").some(type => ["公园", "森林公园", "植物园"].includes(type));
  return distanceMeters(search.center, place.location) <= search.radius_meters
    && (search.category === "all" || place.category === search.category)
    && (!search.placeKind || park);
}

export function NearbyPage() {
  const [state, update] = useNearbyState();
  const { filters, change, error: preferenceError, ready, signature } = useDiscoveryFilters();
  const location = useLocation();
  const navigate = useNavigate();
  const { remember, scene, update: updateScene } = useScene();
  const assistant = useOptionalTravelAssistant();
  const account = useAccount();
  const [initializedKey, setInitializedKey] = useState("");
  const [busy, setBusy] = useState<"" | "results" | "more">("");
  const [error, setError] = useState("");
  const [geoStatus, setGeoStatus] = useState("");
  const [locating, setLocating] = useState(false);
  const [centerBusy, setCenterBusy] = useState(false);
  const [centerCandidates, setCenterCandidates] = useState<ExplorePlace[]>([]);
  const [picking, setPicking] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [panelWidth, setPanelWidth] = useState(0);
  const [previewPlace, setPreviewPlace] = useState<ExplorePlace>();
  const [mapFocus, setMapFocus] = useState<{ id: string; request: number }>();
  const panel = useRef<HTMLElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const request = useRef<AbortController | null>(null);
  const restoredSearch = useRef({ applied: state.applied, results: state.results, signature: state.appliedPreferenceSignature });
  const centerRequest = useRef<AbortController | null>(null);
  const locationRequest = useRef({ revision: 0 });
  const currentPath = location.pathname;
  const routeContext = location.state as { city?: string; place?: ExplorePlace } | null;

  const setCenter = useCallback((center: ExplorePoint, name: string, city: string, origin: NearbyState["centerOrigin"], recenter = true) => {
    update(current => ({
      center, centerName: name, centerInput: origin === "place" ? name : "",
      city, cityInput: city, centerOrigin: origin,
      results: undefined, applied: undefined, selected: undefined, scroll: 0,
      ...(city !== current.city ? { compared: [], compareOpen: false } : {}),
      ...(recenter ? { mapView: { center, zoom: origin === "location" || origin === "place" ? 15 : 14 }, mapRevision: current.mapRevision + 1 } : {}),
    }));
    if (list.current) list.current.scrollTop = 0;
  }, [update]);

  useEffect(() => {
    if (initializedKey === location.key) return;
    const name = routeContext?.place?.city || routeContext?.city || state.city || scene.city;
    const city = cityByName(name) || defaultCity;
    const place = routeContext?.place;
    locationRequest.current.revision++;
    centerRequest.current?.abort();
    setLocating(false);
    setCenterBusy(false);
    if (place && (state.centerOrigin !== "place" || state.centerName !== place.name || state.city !== name || state.center?.latitude !== place.location.latitude || state.center?.longitude !== place.location.longitude)) setCenter(place.location, place.name, name || city.official, "place");
    else if (!state.center || (routeContext?.city && city.official !== state.city)) {
      setCenter(cityPoint(city), `${city.name}中心`, city.official, name && cityByName(name) ? "city" : "default");
    }
    setInitializedKey(location.key);
  }, [initializedKey, location.key, routeContext, scene.city, setCenter, state.center, state.centerName, state.centerOrigin, state.city]);

  useEffect(() => {
    const element = panel.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => setPanelWidth(entry.contentRect.width));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (list.current) list.current.scrollTop = state.scroll;
    const permissionRead = locationRequest.current;
    return () => {
      centerRequest.current?.abort();
      request.current?.abort();
      permissionRead.revision++;
    };
    // The scroll bookmark belongs to the incoming visit; updates must not move the list.
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const locate = useCallback(async () => {
    const id = ++locationRequest.current.revision;
    centerRequest.current?.abort();
    setCenterBusy(false);
    setGeoStatus("");
    setLocating(true);
    try {
      if (!navigator.geolocation) throw Error("浏览器无法读取定位，请手动选择城市。");
      const position = await new Promise<GeolocationPosition>((resolve, reject) =>
        navigator.geolocation.getCurrentPosition(resolve, reject, { enableHighAccuracy: true, timeout: 12000, maximumAge: 60000 }));
      if (id !== locationRequest.current.revision) return;
      if (!Number.isFinite(position.coords.accuracy) || position.coords.accuracy > 1500) {
        throw Error("当前位置精度不足，请重试或手动选择城市。");
      }
      const point = wgs84ToGcj02(position.coords.longitude, position.coords.latitude);
      const city = await locateCity(point);
      if (id !== locationRequest.current.revision) return;
      setCenter(point, "我的位置", city, "location");
      setCenterCandidates([]);
    } catch (failure) {
      if (id !== locationRequest.current.revision) return;
      setGeoStatus(typeof failure === "object" && failure && "code" in failure
        ? failure.code === 1 ? "定位权限未开启，仍可手动选择城市。" : "暂时无法读取当前位置，请重试或手动选城。"
        : problem(failure));
    } finally {
      if (id === locationRequest.current.revision) setLocating(false);
    }
  }, [setCenter]);

  useEffect(() => {
    if (accountsEnabled) return;
    if (initializedKey !== location.key || routeContext?.city || routeContext?.place || state.centerOrigin !== "default") return;
    let cancelled = false;
    const revision = locationRequest.current.revision;
    void navigator.permissions?.query({ name: "geolocation" }).then(permission => {
      if (!cancelled && permission.state === "granted" && locationRequest.current.revision === revision) void locate();
    }).catch(() => { /* The browser may only expose permissions through its prompt. */ });
    return () => { cancelled = true; };
  }, [initializedKey, locate, location.key, routeContext, state.centerOrigin]);

  function manualSelection() {
    locationRequest.current.revision++;
    setLocating(false);
    setGeoStatus("");
  }

  function chooseCity(city: ReturnType<typeof citySuggestions>[number]["city"]) {
    manualSelection();
    centerRequest.current?.abort();
    setCenterBusy(false);
    setCenterCandidates([]);
    setCenter(cityPoint(city), `${city.name}中心`, city.official, "city");
  }

  async function findCenter() {
    if (!state.centerInput.trim() || !state.city) return;
    manualSelection();
    centerRequest.current?.abort();
    const controller = new AbortController();
    centerRequest.current = controller;
    setCenterBusy(true);
    setCenterCandidates([]);
    setError("");
    try {
      const result = await repository.search({ city: state.city, q: state.centerInput.trim(), category: "all" }, controller.signal);
      if (controller.signal.aborted) return;
      setCenterCandidates(result.items);
      if (!result.items.length) setError("没有找到这个出发位置，试试车站、酒店或更具体的地点名称。");
    } catch (failure) {
      if (!controller.signal.aborted) setError(problem(failure));
    } finally {
      if (!controller.signal.aborted) setCenterBusy(false);
    }
  }

  const { city, center, searchQuery = "", category, park } = state;
  const search = useMemo<NearbyQuery | undefined>(() => center && city ? ({
    city, center, category, query: park && !searchQuery.includes("公园") ? `${searchQuery} 公园`.trim() : searchQuery,
    radius_meters: filters.radius_meters, min_rating: filters.min_rating ?? undefined,
    max_food_price_yuan: filters.max_food_price_yuan ?? undefined, include_unknown: filters.include_unknown,
    use_preferences: filters.use_preferences, ...(park ? { placeKind: "park" } : {}),
  }) : undefined, [category, center, city, filters, park, searchQuery]);

  useEffect(() => {
    if (!ready || !search || initializedKey !== location.key) return;
    const saved = restoredSearch.current;
    if (!refresh && saved.results && saved.signature === signature && JSON.stringify(saved.applied) === JSON.stringify(search)) return;
    restoredSearch.current = { applied: undefined, results: undefined, signature: undefined };
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setBusy("results");
    setError("");
    void repository.discover({ city: search.city, q: search.query, category: search.category },
      { ...asDiscoveryFilters(filters), center: search.center }, controller.signal).then(result => {
      if (controller.signal.aborted) return;
      const items = result.items.filter(place => matchesSearch(place, search));
      update(current => ({
        results: { ...result, items },
        applied: search,
        appliedPreferenceSignature: signature,
        selected: items.find(place => place.id === current.selected)?.id,
      }));
    }).catch(failure => {
      if (!controller.signal.aborted) setError(problem(failure));
    }).finally(() => {
      if (!controller.signal.aborted) setBusy("");
    });
    return () => controller.abort();
  }, [filters, initializedKey, location.key, ready, refresh, search, signature, update]);

  const hasAppliedSearch = !!search && JSON.stringify(search) === JSON.stringify(state.applied);
  const results = hasAppliedSearch ? state.results : undefined;
  const items = results?.items;
  const selected = items?.find(place => place.id === state.selected);
  const markers = useMemo(() => items?.map(place => ({ point: place.location, id: place.id, label: place.name })) ?? [], [items]);
  // AMap accepts the fit margins in top, bottom, left, right order.
  const fitPadding = useMemo(() => panelWidth && window.innerWidth > 840
    ? [48, 48, panelWidth + 44, 56] : [48, 48, 52, 52], [panelWidth]);

  async function loadMore() {
    const applied = state.applied;
    if (!applied || !results?.has_more) return;
    const controller = new AbortController();
    request.current = controller;
    setBusy("more");
    setError("");
    try {
      const next = await repository.discover({ city: applied.city, q: applied.query, category: applied.category, page: (results.page ?? 1) + 1 },
        { ...asDiscoveryFilters(filters), center: applied.center }, controller.signal);
      if (controller.signal.aborted) return;
      const places = next.items.filter(place => matchesSearch(place, applied));
      update({ results: { ...next, items: [...new Map([...results.items, ...places].map(place => [place.id, place])).values()] } });
    } catch (failure) {
      if (!controller.signal.aborted) setError(problem(failure));
    } finally {
      if (!controller.signal.aborted) setBusy("");
    }
  }

  function leave(place: ExplorePlace) {
    remember(place);
    update({ scroll: list.current?.scrollTop ?? 0 });
    updateScene({ returnTo: currentPath });
  }
  function route(place: ExplorePlace) {
    leave(place);
    if (state.applied && !scene.routes[place.id]?.origin) updateScene({
      returnTo: currentPath,
      routes: { ...scene.routes, [place.id]: { origin: state.applied.center, originName: "附近搜索中心", query: "", mode: scene.routes[place.id]?.mode ?? "walk" } },
    });
    navigate(`/places/${place.id}/route`, { state: { from: currentPath } });
  }
  function compare(place: ExplorePlace) {
    if (state.compared.some(item => item.id === place.id)) update({ compared: state.compared.filter(item => item.id !== place.id) });
    else if (state.compared.length < 8) update({ compared: [...state.compared, place] });
    else setError("最多同时比较 8 个地点，请先移除一个。");
  }
  function ask(places: ExplorePlace[]) {
    if (!state.applied || !hasAppliedSearch) return;
    if (!assistant) { account?.requireLogin("登录后可与旅行助手讨论这些地点。"); return; }
    places.forEach(remember);
    assistant.openAssistant({
      places, place: places.length === 1 ? places[0] : undefined, city: state.applied.city,
      discovery: state.applied, returnTo: currentPath,
      prompt: `请结合我当前的附近筛选条件${places.length > 1 ? "比较" : "介绍"}这${places.length}个真实地点：${places.map(place => place.name).join("、")}。请比较已查询到的地址、评分、餐饮参考消费和距搜索中心的直线距离，并给出选择建议；缺失字段明确写未知。`,
    });
  }

  function showOnMap(place: ExplorePlace) {
    setPicking(false);
    update({ view: "split", selected: place.id });
    setMapFocus(current => ({ id: place.id, request: (current?.request ?? 0) + 1 }));
  }

  function chooseKind(kind: PlaceKind) {
    update({ category: kind === "park" ? "sight" : kind, park: kind === "park", categoryExplicit: true, searchQuery: state.query.trim() });
  }
  function chooseMapPoint(point: ExplorePoint) {
    manualSelection();
    setPicking(false);
    setCenter(point, "地图选定位置", city, "map", false);
  }

  const displayCity = cityByName(city);
  const title = displayCity?.name || city || defaultCity.name;
  const origin = state.centerOrigin === "location" ? "使用当前位置"
    : state.centerOrigin === "default" ? `${displayCity?.region ?? defaultCity.region} · 默认城市`
    : state.centerName || displayCity?.region || "城市周边";
  const currentKind = park ? "park" : state.categoryExplicit ? category : inferNearbyCategory(state.query);
  const moved = !!(center && state.mapView && distanceMeters(center, state.mapView.center) > 50);
  const actions = (place: ExplorePlace) => <div className="nearby-place-actions">
    <Link to={`/places/${place.id}`} state={{ from: currentPath }} onClick={() => leave(place)}>查看详情 <ArrowRight size={14}/></Link>
    <button type="button" onClick={() => route(place)}>怎么去</button>
    <button type="button" aria-pressed={state.compared.some(item => item.id === place.id)} onClick={() => compare(place)}>
      {state.compared.some(item => item.id === place.id) ? "已加入比较" : "加入比较"}
    </button>
    <button type="button" onClick={() => ask([place])}><Sparkles size={14}/>问问 AI</button>
  </div>;

  return <main className={`nearby-page${state.view === "list" ? " is-list-view" : ""}`}>
    {center && state.view === "split" && <div className="nearby-map-panel">
      <ExploreMap key={state.mapRevision} center={center} points={markers} selectedId={state.selected} focus={mapFocus}
        onSelect={id => { update({ selected: id }); list.current?.scrollTo?.({ top: 0, behavior: "smooth" }); }}
        savedView={state.mapView} onViewChange={mapView => update({ mapView })} fitPadding={fitPadding} controlPosition="RT"
        pickMode={picking} pickLabel="搜索中心" onPickPoint={chooseMapPoint} ariaLabel="附近地点地图"/>
      <div className="nearby-map-controls">
        <span>{title} · 高德地图</span>
        <button type="button" aria-label="回到搜索中心" title="回到搜索中心"
          onClick={() => update(current => ({ mapView: { center, zoom: 14 }, mapRevision: current.mapRevision + 1 }))}><LocateFixed size={18}/></button>
      </div>
      <div className="nearby-map-options">
        <button type="button" aria-pressed={picking} onClick={() => setPicking(!picking)}><MapPin size={14}/>地图选点</button>
        {moved && <button type="button" onClick={() => state.mapView && chooseMapPoint(state.mapView.center)}>搜索此区域</button>}
      </div>
    </div>}
    <section ref={panel} className="nearby-panel" aria-label="探索附近">
      <div className="nearby-top">
        <CityChooser title={title} detail={origin} choose={chooseCity}/>
        <button type="button" className="nearby-locate" disabled={locating} onClick={() => void locate()}>
          <LocateFixed size={16}/>{locating ? "正在定位…" : "使用当前位置"}
        </button>
        <div className="nearby-kinds" aria-label="附近地点分类">
          {kinds.map(([value, label]) => <button type="button" key={value} aria-pressed={value === currentKind} onClick={() => chooseKind(value)}>{label}</button>)}
        </div>
        {geoStatus && <p className="nearby-geo-status" role="status">{geoStatus}</p>}
      </div>
      <div className="nearby-panel-body" ref={list} tabIndex={0} aria-label="附近地点列表">
        <div className="nearby-results-heading">
          <h2>附近推荐</h2>
          <small>{busy === "results" ? "正在搜索…" : results ? `${results.items.length} 处 · 直线距离 · 高德地图` : ""}</small>
          <button type="button" onClick={() => update({ view: state.view === "split" ? "list" : "split" })}>{state.view === "split" ? "仅列表" : "显示地图"}</button>
        </div>
        {(error || preferenceError) && <p className="nearby-error" role="alert">{error || preferenceError} {error && <button type="button" onClick={() => setRefresh(current => current + 1)}>重新搜索</button>}</p>}
        {busy === "results" && !results && <p className="nearby-empty" role="status">正在读取所选区域的地点…</p>}
        {results && !items?.length && busy !== "results" && <p className="nearby-empty">附近没有符合条件的地点。可切换类别或扩大范围。</p>}
        {selected && <article className="nearby-selected">
          <h3>{selected.name}</h3>
          <p>{selected.address || "地址暂无"}{selected.district ? ` · ${selected.district}` : ""}</p>
          <p>{selected.rating == null ? "评分暂无" : `${selected.rating} / 5`}{selected.reference_cost_yuan == null ? "" : ` · 人均参考 ¥${selected.reference_cost_yuan}`}</p>
          {selected.recommendation_reasons?.map(reason => <p key={reason}>{reason}</p>)}
          {actions(selected)}
        </article>}
        <div className="nearby-grid">
          {items?.map((place, index) => <button type="button" key={place.id} className="nearby-place" data-place-id={place.id}
            aria-pressed={selected?.id === place.id} aria-haspopup="dialog"
            onClick={() => { update({ selected: place.id }); setPreviewPlace(place); }}>
            <span className="nearby-number">{index + 1}</span>
            <span className="nearby-place-summary"><strong>{place.name}</strong>
              <small>{state.applied?.placeKind === "park" ? "公园" : labels[place.category]} · {center && distanceLabel(distanceMeters(center, place.location))}</small>
            </span>
          </button>)}
        </div>
        {results?.has_more && <button type="button" className="nearby-more" disabled={!!busy} onClick={() => void loadMore()}>{busy === "more" ? "正在加载…" : "继续浏览附近"}</button>}
        {state.compared.length > 0 && <section className="nearby-compare" aria-label="比较候选地点">
          <div className="nearby-results-heading"><h2>比较地点 <small>{state.compared.length}/8</small></h2>
            <button type="button" disabled={state.compared.length < 2} onClick={() => update({ compareOpen: !state.compareOpen })}>{state.compareOpen ? "收起对比" : "查看对比"}</button>
            <button type="button" disabled={state.compared.length < 2 || !hasAppliedSearch} onClick={() => ask(state.compared)}><Sparkles size={14}/>请 AI 比较</button>
          </div>
          <div className="nearby-compare-chips">{state.compared.map(place => <button type="button" key={place.id} aria-label={`移除${place.name}`} onClick={() => compare(place)}>{place.name}<X size={13}/></button>)}</div>
          {state.compareOpen && <div className="nearby-comparison-table"><table>
            <thead><tr><th>地点</th><th>直线距离</th><th>评分</th><th>人均参考消费</th><th>路线</th></tr></thead>
            <tbody>{state.compared.map(place => <tr key={place.id}>
              <th><Link to={`/places/${place.id}`} state={{ from: currentPath }} onClick={() => leave(place)}>{place.name}</Link></th>
              <td>{center ? distanceLabel(distanceMeters(center, place.location)) : "暂无"}</td>
              <td>{place.rating == null ? "暂无" : `${place.rating}/5`}</td>
              <td>{place.reference_cost_yuan == null ? "暂无" : `约¥${place.reference_cost_yuan}`}</td>
              <td><button type="button" onClick={() => route(place)}>怎么去</button></td>
            </tr>)}</tbody>
          </table></div>}
        </section>}
      </div>
      <div className="nearby-panel-footer">
        <details className="nearby-filters">
          <summary><SlidersHorizontal size={15}/>附近筛选</summary>
          <div className="nearby-filter-content">
            <form onSubmit={event => {
              event.preventDefault();
              const keyword = state.query.trim();
              if (keyword === searchQuery) setRefresh(current => current + 1);
              update({ searchQuery: keyword, ...(state.categoryExplicit ? {} : { category: inferNearbyCategory(state.query) }) });
            }}>
              <label>附近关键词<input aria-label="附近关键词" value={state.query} onChange={event => update({ query: event.target.value })} placeholder="如茶馆、面馆、公园" maxLength={100}/></label>
              <button type="submit"><Search size={15}/>搜索</button>
            </form>
            <form onSubmit={event => { event.preventDefault(); void findCenter(); }}>
              <label>搜索中心<input aria-label="搜索中心名称" value={state.centerInput} onChange={event => update({ centerInput: event.target.value })} placeholder="如酒店、车站或景点" maxLength={100}/></label>
              <button type="submit" disabled={centerBusy || !state.centerInput.trim()}>{centerBusy ? "查找中…" : "查找位置"}</button>
            </form>
            {centerCandidates.length > 0 && <ul className="nearby-center-results">{centerCandidates.map(place => <li key={place.id}>
              <button type="button" onClick={() => { manualSelection(); setCenter(place.location, place.name, place.city || city, "place"); setCenterCandidates([]); }}>{place.name}<small>{place.address}</small></button>
            </li>)}</ul>}
            <div className="nearby-filter-selects">
              <label>距离范围<select value={filters.radius_meters} onChange={event => change({ radius_meters: Number(event.target.value) })}>{[500,1000,3000,5000,10000].map(value => <option key={value} value={value}>{distanceLabel(value)}</option>)}</select></label>
              <label>最低评分<select value={filters.min_rating ?? ""} onChange={event => change({ min_rating: event.target.value ? Number(event.target.value) : null })}><option value="">不限</option>{[3,3.5,4,4.5].map(value => <option key={value} value={value}>{value}分</option>)}</select></label>
              <label>餐饮人均参考消费<select aria-label="最高参考消费" value={filters.max_food_price_yuan ?? ""} onChange={event => change({ max_food_price_yuan: event.target.value ? Number(event.target.value) : null })}><option value="">不限</option>{[30,50,100,200,500].map(value => <option key={value} value={value}>¥{value}以内</option>)}</select></label>
            </div>
            <label className="nearby-check"><input type="checkbox" checked={filters.include_unknown} onChange={event => change({ include_unknown: event.target.checked })}/>保留评分或消费未知的地点</label>
            <label className="nearby-check"><input type="checkbox" checked={filters.use_preferences} onChange={event => change({ use_preferences: event.target.checked })}/>按已保存兴趣排序</label>
            <Link to="/preferences" state={{ preferencesReturnTo: location.pathname + location.search, preferencesReturnState: location.state }}>编辑兴趣偏好</Link>
          </div>
        </details>
        <Link to="/explore/search">搜索城市或地点 <ArrowRight size={14}/></Link>
      </div>
    </section>
    {previewPlace && <PlacePreviewDialog
      key={previewPlace.id}
      target={{ id: previewPlace.id, name: previewPlace.name, initialPlace: previewPlace }}
      repository={repository}
      returnTo={currentPath}
      onDismiss={() => setPreviewPlace(undefined)}
      onLocate={() => showOnMap(previewPlace)}
      onOpenDetails={() => leave(previewPlace)}
    />}
  </main>;
}
