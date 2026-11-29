import { useId, type ReactNode } from "react";
import { BusFront, Car, Coffee, Footprints, Landmark, Leaf, MapPin, ShoppingBag, Utensils } from "lucide-react";
import type { PlaceCategory, RouteLeg } from "../domain/types";
import "./ItineraryTimeline.css";

const icons = {
  sight: MapPin,
  food: Utensils,
  culture: Landmark,
  nature: Leaf,
  shopping: ShoppingBag,
  rest: Coffee,
  walk: Footprints,
  transit: BusFront,
  driving: Car,
};
type EventKind = PlaceCategory | RouteLeg["mode"] | "rest";

export function ItineraryDayTabs({ days, active, onSelect, children }: {
  days: { id: string; label: string; date?: string }[];
  active: string | undefined;
  onSelect: (id: string) => void;
  children: ReactNode;
}) {
  const id = useId();
  const panelId = `${id}-content`;
  const currentIndex = days.findIndex(day => day.id === active);
  const tabId = (index: number) => `${id}-day-${index}`;
  if (!days.length) return children;
  return (
    <>
      <div className="itinerary-day-tabs" role="tablist" aria-label="旅行日期">
        {days.map((day, index) => (
          <button
            type="button"
            role="tab"
            key={day.id}
            id={tabId(index)}
            tabIndex={index === currentIndex ? 0 : -1}
            aria-selected={index === currentIndex}
            aria-controls={panelId}
            onClick={() => onSelect(day.id)}
            onKeyDown={event => {
              const target = {
                ArrowLeft: (index - 1 + days.length) % days.length,
                ArrowRight: (index + 1) % days.length,
                Home: 0,
                End: days.length - 1,
              }[event.key];
              if (target === undefined || !days[target]) return;
              event.preventDefault();
              onSelect(days[target].id);
              document.getElementById(tabId(target))?.focus();
            }}
          >
            {day.label}
            {day.date && <time dateTime={day.date}>{day.date.slice(5)}</time>}
          </button>
        ))}
      </div>
      <div className="itinerary-day-content" role="tabpanel" id={panelId} aria-labelledby={tabId(currentIndex)}>
        {children}
      </div>
    </>
  );
}

export function ItineraryEvent({ title, kind, start, end, duration, compact, status, children }: {
  title: string;
  kind: EventKind;
  start?: string;
  end?: string;
  duration?: string;
  compact?: boolean;
  status?: string;
  children?: ReactNode;
}) {
  const Icon = icons[kind] || MapPin;
  return (
    <li className="itinerary-event" data-kind={kind} data-status={status} data-compact={compact || undefined}>
      <div className="itinerary-event-card">
        <span className="itinerary-event-icon"><Icon aria-hidden="true" size={20} /></span>
        <div className="itinerary-event-intro">
          <h3>{title}</h3>
          {duration && <span>{duration}</span>}
        </div>
        {start && <span className="itinerary-event-time"><time dateTime={start}>{start}</time>{end && <>–<time dateTime={end.slice(-5)}>{end}</time></>}</span>}
        {children && <div className="itinerary-event-details">{children}</div>}
      </div>
    </li>
  );
}
