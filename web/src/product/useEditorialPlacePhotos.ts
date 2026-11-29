import { useEffect, useState } from "react";
import { approvedPhotos } from "../data/placeContentRepository";
import { loadCityPhotos } from "../journeys/HandbookPhotos";

type CityPhotos = Awaited<ReturnType<typeof loadCityPhotos>>;

function cityKey(city: string) {
  return city.trim().replace(/市$/, "");
}

export function useEditorialPlacePhotos(cities: string[]) {
  const activeCities = JSON.stringify([...new Set(cities.map(cityKey).filter(Boolean))].slice(0, 4).sort());
  const [loaded, setLoaded] = useState(new Map<string, CityPhotos>());
  useEffect(() => {
    let active = true;
    for (const city of JSON.parse(activeCities) as string[]) {
      // The trip and chat surfaces share the photo catalogue and its request cache.
      void loadCityPhotos(city).then(photos => {
        if (active) setLoaded(previous => new Map([...previous, [city, photos]]));
      }).catch(() => {});
    }
    return () => { active = false; };
  }, [activeCities]);

  return (city: string, placeId: string, providerPlaceId?: string) => {
    const entry = loaded.get(cityKey(city))?.find(place => place.ref.place_id === placeId &&
      (!providerPlaceId || place.ref.external_ref.provider_place_id === providerPlaceId));
    return entry ? approvedPhotos(entry.images, placeId, entry.ref.external_ref.provider_place_id) : [];
  };
}
