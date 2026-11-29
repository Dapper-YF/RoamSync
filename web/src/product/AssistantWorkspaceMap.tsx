import { ArrowUpRight, MapPin, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import type { ExplorePlace, ExplorePoint, ExploreRepository } from "../domain/explore";
import type { AssistantSession, CandidatePresentation } from "../domain/types";
import { ExploreMap, type MapFocus } from "./ExploreMap";

type AssistantMessage = AssistantSession["messages"][number];
export type AssistantMapPlace = { id: string; label: string; point: ExplorePoint };

export const assistantPlaceId = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

function verifiedPoint(value: { coordinate_system?: string; longitude?: number | null; latitude?: number | null }): ExplorePoint | undefined {
  const { longitude, latitude, coordinate_system } = value;
  if (coordinate_system?.toLowerCase() !== "gcj02" ||
      typeof longitude !== "number" || !Number.isFinite(longitude) || Math.abs(longitude) > 180 ||
      typeof latitude !== "number" || !Number.isFinite(latitude) || Math.abs(latitude) > 90) return;
  return { longitude, latitude, coordinate_system: "gcj02" };
}

function uniquePlaces(points: AssistantMapPlace[]) {
  return Array.from(new Map(points.map(point => [point.id, point])).values());
}

type PlaceCard = NonNullable<AssistantMessage["place_cards"]>[number];

export function messagePlaceCards(message: AssistantMessage) {
  const presentation = message.presentation;
  const cards = new Map<string, PlaceCard>();
  for (const card of message.place_cards ?? []) {
    if (assistantPlaceId.test(card.place.place_id)) cards.set(card.place.place_id, card);
  }
  if (presentation?.version === 1) {
    for (const insert of presentation.inserts) {
      if (insert.type !== "map") continue;
      const resource = presentation.resources[insert.ref];
      if (!resource || !("cards" in resource)) continue;
      for (const card of resource.cards) {
        const id = card.place.place_id;
        if (!assistantPlaceId.test(id)) continue;
        const existing = cards.get(id);
        cards.set(id, existing
          ? { ...existing, reason_kind: card.reason_kind, place: { ...existing.place, ...card.place } }
          : card);
      }
    }
  }
  return [...cards.values()];
}

export function messageMapPlaces(cards: PlaceCard[]): AssistantMapPlace[] {
  return uniquePlaces(cards.flatMap(card => {
    const point = verifiedPoint(card.place);
    return point ? [{ id: card.place.place_id, label: card.place.name, point }] : [];
  }));
}

export function candidateMapPoints(candidate: CandidatePresentation | null | undefined, resolved: AssistantMapPlace[], cards: PlaceCard[]) {
  const resolvedById = new Map(resolved.map(point => [point.id, point]));
  const stored = new Map(cards.flatMap(({ place }) => {
    const providerRef = place.external_ref;
    const point = verifiedPoint(place);
    return providerRef?.provider === "amap" && point
      ? [[`${place.place_id}:${providerRef.provider_place_id}`, point] as const] : [];
  }));
  return uniquePlaces(candidate?.stops.flatMap(stop => {
    const ref = stop.place_ref;
    if (!ref || ref.external_ref.provider !== "amap" || !assistantPlaceId.test(ref.place_id)) return [];
    const live = resolvedById.get(ref.place_id);
    const point = live?.point ?? stored.get(`${ref.place_id}:${ref.external_ref.provider_place_id}`);
    return point ? [{ id: ref.place_id, label: stop.name, point }] : [];
  }) ?? []);
}

export function useCandidateMapPlaces(candidate: CandidatePresentation | null | undefined, repository: ExploreRepository) {
  const key = JSON.stringify(candidate?.stops.flatMap(stop => {
    const ref = stop.place_ref;
    return ref && assistantPlaceId.test(ref.place_id) ? [[ref.place_id, ref.external_ref.provider_place_id, stop.name]] : [];
  }) ?? []);
  const [resolved, setResolved] = useState<{ key: string; points: AssistantMapPlace[]; details: Map<string, ExplorePlace> }>();
  useEffect(() => {
    const references = JSON.parse(key) as [string, string, string][];
    if (!references.length) return;
    const controller = new AbortController();
    const unique = new Map(references.map(reference => [reference[0], reference]));
    void Promise.allSettled(Array.from(unique.values(), async ([id, providerId, label]) => {
      const place = await repository.detail(id, controller.signal);
      if (place.id !== id || place.provider_place_id !== providerId) return;
      const point = verifiedPoint(place.location);
      return { id, label, point, place };
    })).then(results => {
      if (controller.signal.aborted) return;
      const places = results.flatMap(result => result.status === "fulfilled" && result.value ? [result.value] : []);
      setResolved({
        key,
        points: places.flatMap(({ id, label, point }) => point ? [{ id, label, point }] : []),
        details: new Map(places.map(({ id, place }) => [id, place])),
      });
    });
    return () => controller.abort();
  }, [key, repository]);
  return useMemo(() => ({
    points: resolved?.key === key ? resolved.points : [],
    details: resolved?.key === key ? resolved.details : new Map<string, ExplorePlace>(),
    loading: key !== "[]" && key !== resolved?.key,
  }), [key, resolved]);
}

export function AssistantWorkspaceMap({ id, places, loading, visible, onClose, focus, onFocus }: {
  id: string;
  places: AssistantMapPlace[];
  loading: boolean;
  visible: boolean;
  onClose: () => void;
  focus?: MapFocus;
  onFocus: (placeId: string) => void;
}) {
  const view = useRef<{ scene: string; center: ExplorePoint; zoom: number } | undefined>(undefined);
  const selected = places.find(place => place.id === focus?.id) ?? places[0];
  const scene = places.map(({ id, point }) => `${id}:${point.longitude}:${point.latitude}`).join(",");
  return (
    <section id={id} className="v6-chat-map" aria-label="对话地图" hidden={!visible}>
      <div className="v6-chat-dock-heading">
        <h2><MapPin size={17} aria-hidden="true" />地图</h2>
        <button type="button" onClick={onClose} aria-label="关闭对话地图"><X size={17} /></button>
      </div>
      {visible && selected ? <>
        <ExploreMap
          center={places[0].point}
          points={places}
          ariaLabel="对话中的地点地图"
          selectedId={selected.id}
          onSelect={onFocus}
          focus={focus}
          focusZoom={17}
          fitScene={scene}
          savedView={view.current?.scene === scene ? view.current : undefined}
          onViewChange={next => { view.current = { scene, ...next }; }}
        />
        <div className="v6-chat-map-places">
          <label className="sr-only" htmlFor={id + "-select"}>地图地点</label>
          <select id={id + "-select"} value={selected.id} onChange={event => onFocus(event.target.value)}>
            {places.map(place => <option key={place.id} value={place.id}>{place.label}</option>)}
          </select>
          <Link state={{ from: "/assistant" }} to={`/places/${encodeURIComponent(selected.id)}`} aria-label={`查看${selected.label}详情`}>
            <ArrowUpRight size={16} aria-hidden="true" />
          </Link>
        </div>
      </> : <div className="v6-chat-map-empty" role="status">
        <MapPin size={25} aria-hidden="true" />
        <p>{loading ? "正在读取行程地点…" : "对话中出现可定位的地点后，会在这里显示。"}</p>
      </div>}
    </section>
  );
}
