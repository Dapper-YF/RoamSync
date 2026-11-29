import { Link } from "react-router-dom";
import type { Draft } from "../data/draftRepository";
import { clock } from "../product/arrangementApi";
import { useJourneyScene } from "./continuity";
import { stopEnd } from "./handbookModel";
import { ItineraryDayTabs, ItineraryEvent } from "./ItineraryTimeline";
import { addCalendarDays } from "./journeyApi";

export function DraftItineraryTimeline({ draft, disabled, onReview }: {
  draft: Draft;
  disabled: boolean;
  onReview: () => void;
}) {
  const [selected, selectDay] = useJourneyScene(`draft.${draft.id}.timeline-day`, "");
  const days = draft.plan?.days ?? [];
  const schedule = draft.plan?.schedule_constraints;
  const day = days.find(candidate => String(candidate.day_index) === selected) ?? days[0];
  const bounds = day ? {
    start: clock(day.start_time ?? schedule?.daily_start_time),
    end: clock(day.end_time ?? schedule?.daily_end_time),
  } : undefined;
  const activities = (day?.items ?? []).filter(item => item.kind !== "optional");
  const optional = (day?.items ?? []).filter(item => item.kind === "optional");
  const timed = activities.sort((a, b) =>
    (a.start_time || "99:99").localeCompare(b.start_time || "99:99"),
  );
  return (
    <section className="structured-itinerary structured-draft" aria-label="草稿行程概览">
      <header>
        <div><h2>这趟旅行的安排</h2><p>草稿 · 尚未保存为旅行</p></div>
        <button className="journeys-primary" disabled={disabled} onClick={onReview}>查看行程预览</button>
      </header>
      <ItineraryDayTabs
        active={day && String(day.day_index)}
        onSelect={selectDay}
        days={days.map(value => ({
          id: String(value.day_index),
          label: `第${value.day_index}天`,
          date: schedule ? addCalendarDays(schedule.start_date, value.day_index - 1) : undefined,
        }))}
      >
        {day?.title && <h2 className="handbook-date-title">{day.title}</h2>}
        {!!timed.length && <ol className="itinerary-timeline" aria-label="当天时间轴">{timed.map((item, index) => {
          const isRest = item.kind === "rest" || item.kind === "free_window" || item.kind === "blank_day";
          const confirmed = item.place_id && item.identity_status === "provider_confirmed";
          const start = item.kind === "blank_day" ? bounds?.start : clock(item.start_time);
          const end = item.kind === "blank_day" ? bounds?.end
            : clock(item.end_time) || (start ? stopEnd(start, item.duration_minutes ?? undefined) : "");
          const duration = item.duration_minutes == null
            ? (!start ? "时间待定" : undefined)
            : `${!start ? "时间待定 · " : ""}${item.duration_minutes} 分钟`;
          return (
            <ItineraryEvent key={item.item_ref ?? index} title={item.name} kind={isRest ? "rest" : item.kind === "meal" ? "food" : "sight"}
              start={start} end={end} duration={duration} status={isRest ? "free" : undefined}
            >
              {item.note && <p>{item.note}</p>}
              {confirmed && <Link to={`/places/${encodeURIComponent(item.place_id!)}`} state={{ from: `/drafts/${draft.id}` }}>查看地点</Link>}
              {!confirmed && !isRest && item.kind !== "meal" && <span className="itinerary-unverified">地点待核实</span>}
            </ItineraryEvent>
          );
        })}</ol>}
        {optional.length > 0 && (
          <section className="handbook-unscheduled" aria-label="这天的备选事项">
            <h3>备选 · 尚未排入日程</h3>
            <ul>{optional.map((item, index) => <li key={item.item_ref ?? index}>
              <strong>{item.name}</strong>{item.note && <p>{item.note}</p>}
            </li>)}</ul>
          </section>
        )}
        {!timed.length && !optional.length && <p>这一天还没安排活动。</p>}
      </ItineraryDayTabs>
    </section>
  );
}
