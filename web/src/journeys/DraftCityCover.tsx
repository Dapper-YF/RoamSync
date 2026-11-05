import { useEffect, useState } from "react";
import { Info } from "lucide-react";
import { approvedPhotos } from "../data/placeContentRepository";
import { PlaceCover } from "../components/PlacePhotos";
import type { ExplorePhoto } from "../domain/explore";
import { loadCityPhotos } from "./HandbookPhotos";
import catalogue from "./cityLandmarks.json";
import cityAliases from "./cityCoverAliases.json";

type Landmark = (typeof catalogue)[keyof typeof catalogue];
const landmarks: Readonly<Partial<Record<string, Landmark>>> = catalogue;

function CityCover({ city }: { city: string }) {
  const landmark = Object.hasOwn(landmarks, city) ? landmarks[city] : undefined;
  const [photo, setPhoto] = useState<ExplorePhoto>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (landmark && !failed) return;
    let active = true;
    loadCityPhotos(city).then(items => {
      const match = items.flatMap(p => approvedPhotos(p.images, p.ref.place_id, p.ref.external_ref.provider_place_id))[0];
      if (active) setPhoto(match);
    }).catch(() => {});
    return () => { active = false; };
  }, [city, landmark, failed]);

  if (!landmark || failed) {
    return photo ? <div className="draft-city-cover"><PlaceCover photos={[photo]} /></div> : null;
  }

  return <div className="draft-city-cover">
    <figure className="landmark-cover">
      <img loading="lazy" decoding="async" src={`/city-photos/${landmark.file}`} alt={`${city} · ${landmark.landmark}`}
        onError={() => setFailed(true)} />
      <figcaption>{landmark.landmark}</figcaption>
      <details className="landmark-credit">
        <summary aria-label={`查看${landmark.landmark}照片来源`}><Info size={15}/></summary>
        <div><a href={landmark.source} target="_blank" rel="noreferrer">{landmark.artist} · 原图</a>
          <a href={landmark.licenseUrl} target="_blank" rel="noreferrer">{landmark.license}</a>
          <small>已缩放，按封面比例展示</small>
        </div>
      </details>
    </figure>
  </div>;
}

export function DraftCityCover({ city }: { city: string }) {
  const name = city.trim().replace(/市$/, "");
  const aliases: Readonly<Record<string, string>> = cityAliases;
  const key = Object.hasOwn(aliases, name) ? aliases[name] : name;
  return <CityCover key={key} city={key} />;
}
