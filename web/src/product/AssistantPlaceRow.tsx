import type { ReactNode } from "react";
import { ArrowUpRight, MapPin } from "lucide-react";
import { PlaceCover } from "../components/PlacePhotos";
import type { PlacePreviewTarget } from "../components/PlacePreviewDialog";
import "./AssistantPlaceRow.css";

export function AssistantPlaceRow({ place, timing, onPreview, onLocate, children }: {
  place: PlacePreviewTarget;
  timing?: string;
  onPreview: () => void;
  onLocate?: () => void;
  children?: ReactNode;
}) {
  return (
    <article className="assistant-place-row">
      {place.photos?.length ? <PlaceCover photos={place.photos} /> : null}
      <div className="assistant-place-row-copy">
        <h4>
          <button type="button" className="assistant-place-title" onClick={onLocate ?? onPreview}
            aria-label={onLocate ? `在地图上定位${place.name}` : `查看${place.name}的地点速览`}>
            {place.name}{onLocate ? <MapPin size={14} aria-hidden="true" /> : <ArrowUpRight size={14} aria-hidden="true" />}
          </button>
        </h4>
        {timing && <span className="assistant-place-timing">{timing}</span>}
        {place.description && <p>{place.description}</p>}
        {children && <div className="assistant-place-row-actions">{children}</div>}
      </div>
    </article>
  );
}
