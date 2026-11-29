import { ArrowUpRight, MapPin, Star, X } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import type { ExplorePhoto, ExplorePlace, ExploreRepository } from "../domain/explore";
import { PlaceGallery } from "./PlacePhotos";
import "./PlacePreviewDialog.css";

export interface PlacePreviewTarget {
  id: string;
  name: string;
  providerPlaceId?: string;
  initialPlace?: ExplorePlace;
  description?: string;
  photos?: ExplorePhoto[];
}

interface PlacePreviewDialogProps {
  target: PlacePreviewTarget;
  repository: Pick<ExploreRepository, "detail">;
  onDismiss: () => void;
  onLocate?: () => void;
  onOpenDetails?: () => void;
  returnTo?: string;
}

const categoryLabels: Record<ExplorePlace["category"], string> = {
  sight: "景点", food: "餐饮", hotel: "住宿", other: "",
};

function matchesTarget(place: ExplorePlace | undefined, id: string, providerPlaceId?: string): place is ExplorePlace {
  return !!place && place.id === id && (!providerPlaceId || place.provider_place_id === providerPlaceId);
}

export function PlacePreviewDialog({
  target, repository, onDismiss, onLocate, onOpenDetails, returnTo,
}: PlacePreviewDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const { id, initialPlace } = target;
  const providerPlaceId = target.providerPlaceId ?? initialPlace?.provider_place_id;
  const [attempt, setAttempt] = useState(0);
  const [detail, setDetail] = useState<{ id: string; attempt: number; place?: ExplorePlace }>();
  const loaded = detail?.id === id && detail.attempt === attempt ? detail : undefined;
  const place = loaded?.place ?? (matchesTarget(initialPlace, id, providerPlaceId) ? initialPlace : undefined);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : undefined;
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", "");
    closeRef.current?.focus({ preventScroll: true });
    return () => {
      if (typeof dialog.close === "function" && dialog.open) dialog.close();
      else dialog.removeAttribute("open");
      opener?.focus({ preventScroll: true });
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    async function loadDetail() {
      try {
        const result = await repository.detail(id, controller.signal);
        if (controller.signal.aborted) return;
        setDetail({ id, attempt, place: matchesTarget(result, id, providerPlaceId) ? result : undefined });
      } catch {
        if (!controller.signal.aborted) setDetail({ id, attempt });
      }
    }
    void loadDetail();
    return () => controller.abort();
  }, [attempt, id, providerPlaceId, repository]);

  const name = place?.name || target.name;
  const context = [categoryLabels[place?.category ?? "other"], place?.city?.trim(), place?.district?.trim()]
    .filter((part, index, parts) => part && parts.indexOf(part) === index);
  const photos = place?.photos.length ? place.photos : target.photos ?? [];
  const summary = place?.experience?.summary.trim();
  const reason = target.description?.trim();
  const rating = place?.rating;
  const cost = place?.reference_cost_yuan;
  const showRating = typeof rating === "number" && rating > 0 && rating <= 5;
  const showCost = place?.price_status === "reference" && typeof cost === "number" && Number.isFinite(cost) && cost >= 0;
  const backdropPressed = useRef(false);

  return <dialog ref={dialogRef} className="place-preview" aria-labelledby={titleId}
    onCancel={event => { event.preventDefault(); onDismiss(); }}
    onPointerDown={event => { backdropPressed.current = event.target === event.currentTarget; }}
    onClick={event => { if (backdropPressed.current && event.target === event.currentTarget) onDismiss(); }}>
    <div className="place-preview-card">
      <button ref={closeRef} type="button" className="place-preview-close" aria-label="关闭地点预览" onClick={onDismiss}><X size={20} /></button>
      {photos.length > 0 && <PlaceGallery key={id} photos={photos} name={name} />}
      <div className="place-preview-content">
        {context.length > 0 && <p className="place-preview-category">{context.join(" · ")}</p>}
        <h2 id={titleId}>{name}</h2>
        {summary && <p className="place-preview-summary">{summary}</p>}
        {reason && reason !== summary && <p className="place-preview-reason">{reason}</p>}

        {(place?.address || showRating || showCost) && <dl className="place-preview-facts">
          {place?.address && <div className="place-preview-address">
            <dt><MapPin size={15} aria-hidden="true" /> 地址</dt><dd>{place.address}</dd>
          </div>}
          {showRating && <div><dt><Star size={15} aria-hidden="true" /> 高德评分</dt><dd>{rating} / 5</dd></div>}
          {showCost && <div><dt>人均参考消费</dt><dd>¥{cost}</dd></div>}
        </dl>}

        {!place && (!loaded ? <p className="place-preview-status" role="status">正在读取地点资料…</p>
          : <p className="place-preview-status" role="status">地点资料暂时无法读取。 <button type="button" onClick={() => setAttempt(value => value + 1)}>重试</button></p>)}

        <div className="place-preview-actions">
          {onLocate && <button type="button" onClick={() => { onDismiss(); onLocate(); }}><MapPin size={16} />在地图上定位</button>}
          <Link className="place-preview-primary" to={`/places/${encodeURIComponent(id)}`}
            state={returnTo ? { from: returnTo } : undefined}
            onClick={event => {
              if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
              onOpenDetails?.();
              onDismiss();
            }}>完整地点详情 <ArrowUpRight size={16} aria-hidden="true" /></Link>
        </div>
      </div>
    </div>
  </dialog>;
}
