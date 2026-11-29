import AMapLoader from "@amap/amap-jsapi-loader";
import { LocateFixed, Map as MapIcon, Route, TriangleAlert } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Activity, Coordinates, RouteLeg } from "../domain/types";

interface MapCanvasProps {
  activities: Activity[];
  center?: Coordinates;
  accommodation?: { name: string; coordinates: Coordinates };
  routeLegs: RouteLeg[];
  selectedActivityId: string | null;
  onSelectActivity: (activityId: string) => void;
  fitPadding?: [number, number, number, number];
  zoomOnSelection?: boolean;
  focusRequest?: number;
}

type MapStatus = "loading" | "ready" | "missing-config" | "error";

interface AMapOverlay {
  setMap?: (map: null) => void;
}

interface AMapMarker extends AMapOverlay {
  on: (event: "click", handler: () => void) => void;
  setzIndex?: (index: number) => void;
}

interface AMapInstance {
  addControl: (control: unknown) => void;
  add: (overlays: AMapOverlay[]) => void;
  setFitView: (overlays: AMapOverlay[], immediately: boolean, padding: number[], maxZoom: number) => void;
  panTo: (coordinates: Activity["coordinates"], duration: number) => void;
  setZoomAndCenter: (zoom: number, coordinates: Coordinates, immediately: boolean, duration?: number) => void;
  destroy: () => void;
}

interface AMapNamespace {
  Map: new (container: HTMLDivElement, options: Record<string, unknown>) => AMapInstance;
  Scale: new (options: Record<string, unknown>) => unknown;
  ToolBar: new (options: Record<string, unknown>) => unknown;
  Marker: new (options: Record<string, unknown>) => AMapMarker;
  Polyline: new (options: Record<string, unknown>) => AMapOverlay;
}

export function MapCanvas({ activities, center, accommodation, routeLegs, selectedActivityId, onSelectActivity, fitPadding, zoomOnSelection, focusRequest }: MapCanvasProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<AMapInstance | null>(null);
  const amapRef = useRef<AMapNamespace | null>(null);
  const overlaysRef = useRef<AMapOverlay[]>([]);
  const markersRef = useRef(new Map<string, { button: HTMLButtonElement; marker: AMapMarker }>());
  const [status, setStatus] = useState<MapStatus>("loading");
  const key = import.meta.env.VITE_AMAP_WEB_KEY?.trim();
  const securityCode = import.meta.env.VITE_AMAP_SECURITY_CODE?.trim();

  useEffect(() => {
    const initialCenter = center ?? activities.find(activity => activity.coordinates.every(Number.isFinite))?.coordinates;
    if (!initialCenter) { setStatus("error"); return; }
    if (!key || !securityCode) {
      setStatus("missing-config");
      return;
    }
    if (!containerRef.current) return;

    let cancelled = false;
    window._AMapSecurityConfig = { securityJsCode: securityCode };
    setStatus("loading");
    AMapLoader.load({ key, version: "2.0", plugins: ["AMap.Scale", "AMap.ToolBar"] })
      .then((loadedAMap) => {
        if (cancelled || !containerRef.current) return;
        const AMap = loadedAMap as unknown as AMapNamespace;
        amapRef.current = AMap;
        mapRef.current = new AMap.Map(containerRef.current, {
          viewMode: "2D",
          zoom: 13,
          center: initialCenter,
          mapStyle: "amap://styles/whitesmoke",
        });
        mapRef.current.addControl(new AMap.Scale({ position: "RB" }));
        mapRef.current.addControl(new AMap.ToolBar({ position: "RB", offset: [18, 72] }));
        setStatus("ready");
      })
      .catch(() => !cancelled && setStatus("error"));

    return () => {
      cancelled = true;
      overlaysRef.current.forEach((overlay) => overlay.setMap?.(null));
      overlaysRef.current = [];
      mapRef.current?.destroy();
      mapRef.current = null;
      amapRef.current = null;
    };
  }, [center, key, securityCode, activities.length === 0]);

  useEffect(() => {
    if (status !== "ready" || !mapRef.current || !amapRef.current) return;
    const AMap = amapRef.current;
    overlaysRef.current.forEach((overlay) => overlay.setMap?.(null));
    markersRef.current.clear();
    const markers = activities.map((activity, index) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "map-marker";
      button.textContent = String(index + 1);
      button.title = activity.name;
      button.setAttribute("aria-label", activity.name);
      const marker = new AMap.Marker({
        position: activity.coordinates,
        anchor: "center",
        zIndex: 100,
        content: button,
      });
      button.addEventListener("click", event => {
        event.stopPropagation();
        onSelectActivity(activity.id);
      });
      markersRef.current.set(activity.id, { button, marker });
      return marker;
    });
    const accommodationMarker = accommodation ? new AMap.Marker({
      position: accommodation.coordinates,
      anchor: "center",
      zIndex: 90,
      content: `<div class="map-marker accommodation-marker" aria-label="住宿：${accommodation.name}">住</div>`,
    }) : null;
    const alternativePolylines = routeLegs.flatMap((leg) =>
      (leg.alternatives ?? []).map((alternative) => new AMap.Polyline({
        path: alternative.path,
        strokeColor: "#789d99",
        strokeWeight: 3,
        strokeOpacity: 0.34,
        strokeStyle: "dashed",
        lineJoin: "round",
        zIndex: 40,
      })),
    );
    const routePolylines = routeLegs
      .filter((leg) => (leg.path?.length ?? 0) > 1)
      .map((leg) => new AMap.Polyline({
            path: leg.path,
            strokeColor: "#1b8f83",
            strokeWeight: 5,
            strokeOpacity: 0.82,
            strokeStyle: "solid",
            lineJoin: "round",
            showDir: true,
            zIndex: 50,
          }));
    overlaysRef.current = [...alternativePolylines, ...routePolylines, ...markers, ...(accommodationMarker ? [accommodationMarker] : [])];
    mapRef.current.add(overlaysRef.current);
    if (activities.length > 0) mapRef.current.setFitView(overlaysRef.current, false, fitPadding ?? [92, 92, 92, 430], 15);
  }, [accommodation, activities, onSelectActivity, routeLegs, status, fitPadding]);

  useEffect(() => {
    if (status !== "ready" || !mapRef.current) return;
    for (const [id, { button, marker }] of markersRef.current) {
      const isSelected = id === selectedActivityId;
      button.classList.toggle("is-selected", isSelected);
      button.setAttribute("aria-pressed", String(isSelected));
      marker.setzIndex?.(isSelected ? 150 : 100);
    }
    const selected = activities.find((activity) => activity.id === selectedActivityId);
    if (!selected) return;
    if (zoomOnSelection) {
      const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
      mapRef.current.setZoomAndCenter(17, selected.coordinates, reducedMotion, 360);
    } else mapRef.current.panTo(selected.coordinates, 280);
  }, [accommodation, activities, fitPadding, focusRequest, onSelectActivity, routeLegs, selectedActivityId, status, zoomOnSelection]);

  return (
    <section className="map-stage" aria-label="旅行地图">
      <div ref={containerRef} className="map-container" data-testid="map-container" />
      {status !== "ready" && <MapFallback status={status} activities={activities} />}
      <div className="map-mode-pill"><MapIcon size={16} /> 路线视图</div>
      <div className="map-legend glass-panel">
        <span><i className="legend-dot planned" />计划节点</span>
        {accommodation && <span><i className="legend-dot accommodation" />住宿</span>}
        {routeLegs.some(leg => (leg.path?.length ?? 0) > 1) && <span><i className="legend-line" />已查询路线</span>}
        {routeLegs.some((leg) => (leg.alternatives?.length ?? 0) > 0) && <span><i className="legend-line alternative" />备选路线</span>}
      </div>
      <button className="map-locate glass-button" type="button" aria-label="定位到行程">
        <LocateFixed size={18} />
      </button>
    </section>
  );
}

function MapFallback({ status, activities }: { status: MapStatus; activities: Activity[] }) {
  const isMissing = status === "missing-config";
  return (
    <div className="map-fallback" data-testid="map-fallback">
      <div className="fallback-road road-a" />
      <div className="fallback-road road-b" />
      <div className="fallback-water" />
      {activities.map((activity, index) => (
        <span key={activity.id} className={`fallback-pin pin-${(index % 4) + 1}`}>{index + 1}</span>
      ))}
      <div className="map-config-card glass-panel">
        {status === "loading" ? <span className="spinner" /> : isMissing ? <Route size={22} /> : <TriangleAlert size={22} />}
        <div>
          <strong>{status === "loading" ? "正在载入地图" : "地图暂时无法显示"}</strong>
          <p>{activities.length ? "你仍可查看日程中的地点和路线信息，稍后重试地图。" : "这一天还没有可显示的地点，请先安排活动。"}</p>
        </div>
      </div>
    </div>
  );
}
