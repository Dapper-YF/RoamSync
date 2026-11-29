import { PenLine, Users } from "lucide-react";
import { Link } from "react-router-dom";
import { useAccount } from "../auth/AccountProvider";
import type { DayPlan, Trip } from "../domain/types";
import { cityName } from "./communityApi";

export function TripCommunityLinks({ trip, day }: { trip: Trip; day?: DayPlan }) {
  const account = useAccount();
  const city = cityName(trip.destination);
  if (!city) return null;

  const browse = new URLSearchParams({ city });
  return <nav className="journeys-actions trip-community-links" aria-label="社区">
    <Link className="journeys-secondary" to={`/discover?${browse}`}>
      <Users size={15} aria-hidden="true" />看看当地分享
    </Link>
    {account?.state?.user && day?.activities.some(activity => activity.status !== "skipped") &&
      <Link className="journeys-secondary" to={`/discover/share?${new URLSearchParams({ trip: trip.id, day: day.id })}`}>
        <PenLine size={15} aria-hidden="true" />分享当天路线
      </Link>}
  </nav>;
}
