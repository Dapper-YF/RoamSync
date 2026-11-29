import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { ArrowRight, CalendarDays, MapPin } from "lucide-react";
import { Link } from "react-router-dom";
import { PlaceCover } from "../components/PlacePhotos";
import { ApiTripPlanningRepository } from "../data/apiTripPlanningRepository";
import type { Draft } from "../data/draftRepository";
import { approvedPhotos } from "../data/placeContentRepository";
import type { CanonicalPlaceRef, Coordinates, DayPlan, Trip } from "../domain/types";
import { ChengduDemoGallery, CHENGDU_DEMO_ID } from "./ChengduDemoGallery";
import { loadCityPhotos, matchingIllustration } from "./HandbookPhotos";
import { addCalendarDays } from "./journeyApi";
import "./TripFeatured.css";

const JourneyCityCover = lazy(() => import("./JourneyCityCover"));
const repository = new ApiTripPlanningRepository();
const previewSize = 3;

export type TripFeaturedRecord = { kind: "draft"; draft: Draft } | { kind: "saved"; trip: Trip };

type PhotoIdentity = { ref: CanonicalPlaceRef; coordinates: Coordinates } | { placeId: string };
type CityPhotoCatalog = Awaited<ReturnType<typeof loadCityPhotos>>;
interface PreviewDay {
  key: string | number;
  number: number;
  date?: string;
  title: string;
  names: string[];
  photos: PhotoIdentity[];
}

function draftDays(draft: Draft): PreviewDay[] {
  const start = draft.plan?.schedule_constraints?.start_date;
  return [...(draft.plan?.days ?? [])].sort((a, b) => a.day_index - b.day_index).map(day => ({
    key: day.day_index,
    number: day.day_index,
    date: start ? addCalendarDays(start, day.day_index - 1) : undefined,
    title: day.title,
    names: day.items.map(item => item.name),
    photos: day.items.flatMap(item => item.identity_status === "provider_confirmed" && item.place_id
      ? [{ placeId: item.place_id }] : []),
  }));
}

function savedDays(days: DayPlan[]): PreviewDay[] {
  return [...days].sort((a, b) => a.date.localeCompare(b.date)).map((day, index) => ({
    key: day.id,
    number: index + 1,
    date: day.date,
    title: day.theme,
    names: day.activities.map(activity => activity.name),
    photos: day.activities.flatMap(activity => activity.canonicalPlaceRef
      ? [{ ref: activity.canonicalPlaceRef, coordinates: activity.coordinates }] : []),
  }));
}

function TripDates({ start, end }: { start?: string; end?: string }) {
  return start ? <><time dateTime={start}>{start}</time>{end && end !== start && <> 至 <time dateTime={end}>{end}</time></>}</>
    : <>日期待定</>;
}

export function TripFeatured({ record }: { record: TripFeaturedRecord }) {
  const draft = record.kind === "draft" ? record.draft : undefined;
  const trip = record.kind === "saved" ? record.trip : undefined;
  const tripId = trip?.id;
  const tripVersion = trip?.version;
  const city = draft?.city ?? trip?.destination ?? "";
  const title = draft?.title ?? trip?.title ?? "";
  const start = draft?.plan?.schedule_constraints?.start_date || trip?.startDate;
  const end = draft && start && draft.day_count > 0 ? addCalendarDays(start, draft.day_count - 1) : trip?.endDate;
  const to = draft ? `/drafts/${draft.id}` : `/trips/${tripId}`;
  const [retry, setRetry] = useState(0);
  const loadKey = JSON.stringify([tripId, tripVersion, retry]);
  const [loaded, setLoaded] = useState<{ key: string; days?: DayPlan[] }>();
  const dayRequest = useRef<{ key: string; result: Promise<DayPlan[]> }>(undefined);
  const finished = loaded?.key === loadKey;

  useEffect(() => {
    if (!tripId) return;
    let active = true;
    const result = dayRequest.current?.key === loadKey ? dayRequest.current.result : repository.getDays(tripId);
    dayRequest.current = { key: loadKey, result };
    void result.then(days => {
      if (active) setLoaded({ key: loadKey, days });
    }).catch(() => {
      if (active) setLoaded({ key: loadKey });
    });
    return () => { active = false; };
  }, [loadKey, tripId]);

  const days = draft ? draftDays(draft) : savedDays(finished ? loaded?.days ?? [] : []);
  const phaseLabel = draft ? draft.status === "cancelled" ? "已暂停草稿" : "草稿"
    : trip?.status === "archived" || trip?.archivedAt ? "已归档" : "已保存";
  const visibleDays = days.slice(0, previewSize);
  const needsPhotos = visibleDays.some(day => day.photos.length > 0);
  const [catalog, setCatalog] = useState<{ city: string; photos: CityPhotoCatalog }>();
  useEffect(() => {
    if (!needsPhotos || !city.trim()) return;
    let active = true;
    void loadCityPhotos(city).then(photos => {
      if (active) setCatalog({ city, photos });
    }).catch(() => {});
    return () => { active = false; };
  }, [city, needsPhotos]);

  const photos = catalog?.city === city ? catalog.photos : [];
  return (
    <article className="v6-trip-featured" aria-label="行程预览">
      <header className="v6-trip-featured-header">
        <div className="v6-trip-featured-cover">
          <MapPin size={32} aria-hidden="true" />
          {tripId === CHENGDU_DEMO_ID ? <ChengduDemoGallery tripId={tripId} compact />
            : <Suspense fallback={null}><JourneyCityCover city={city} hero /></Suspense>}
        </div>
        <div className="v6-trip-featured-title">
          <div>
            <h2>{title}</h2>
            <p>{city && <>{city} · </>}<TripDates start={start} end={end} /></p>
          </div>
          <span>{phaseLabel}</span>
        </div>
      </header>
      {tripId && !finished ? <p className="v6-trip-featured-status" role="status">正在读取每日安排…</p>
        : tripId && !loaded?.days ? (
          <div className="v6-trip-featured-status" role="status">
            每日安排暂时无法读取。<button type="button" onClick={() => setRetry(value => value + 1)}>重试</button>
          </div>
        ) : visibleDays.length > 0 ? (
          <ol className="v6-trip-featured-days" aria-label="每日安排预览">
            {visibleDays.map(day => <FeaturedDay key={day.key} day={day} catalog={photos} />)}
          </ol>
        ) : <p className="v6-trip-featured-status">还没有生成每日安排。</p>}
      <Link className="v6-trip-featured-link" to={to}>查看完整行程 <ArrowRight size={15} aria-hidden="true" /></Link>
    </article>
  );
}

function FeaturedDay({ day, catalog }: { day: PreviewDay; catalog: CityPhotoCatalog }) {
  const photos = day.photos.map(identity => {
    const illustration = "ref" in identity
      ? matchingIllustration(catalog, undefined, identity.coordinates, identity.ref)
      : catalog.find(place => place.ref.place_id === identity.placeId);
    return illustration ? approvedPhotos(illustration.images, illustration.ref.place_id, illustration.ref.external_ref.provider_place_id) : [];
  }).find(items => items.length) ?? [];
  const firstNames = day.names.filter(Boolean);
  const count = firstNames.length;
  const text = count ? firstNames.slice(0, 3).join(" · ") + (count > 3 ? ` 等 ${count} 项` : "") : "这一天暂无活动";
  return (
    <li>
      <div className="v6-trip-day-thumbnail">
        <CalendarDays size={20} aria-hidden="true" />
        <PlaceCover photos={photos} />
      </div>
      <div className="v6-trip-day-detail">
        <div><strong>第 {day.number} 天</strong>{day.title && <span>{day.title}</span>}</div>
        <p>{text}</p>
      </div>
      {day.date && <time dateTime={day.date}>{day.date.slice(5)}</time>}
    </li>
  );
}
