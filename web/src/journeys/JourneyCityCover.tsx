import { useEffect, useState } from "react";
import { Info } from "lucide-react";
import { approvedPhotos } from "../data/placeContentRepository";
import { loadCityPhotos } from "./HandbookPhotos";
import catalogue from "./cityLandmarks.json";
import cityAliases from "./cityCoverAliases.json";

type Landmark = (typeof catalogue)[keyof typeof catalogue];
const landmarks: Readonly<Partial<Record<string, Landmark>>> = catalogue;

type CoverPhoto = Omit<Landmark, "file"> & { src: string; changes: string };

function CityCover({ city, hero }: { city: string; hero: boolean }) {
  const landmark = Object.hasOwn(landmarks, city) ? landmarks[city] : undefined;
  const [localFailed, setLocalFailed] = useState(false);
  const [fallbacks, setFallbacks] = useState<CoverPhoto[]>([]);
  const [index, setIndex] = useState(0);
  const [portraitSrc, setPortraitSrc] = useState<string>();
  const useFallback = !landmark || localFailed;

  useEffect(() => {
    if (!useFallback) return;
    let active = true;
    void loadCityPhotos(city).then(items => {
      if (!active) return;
      setFallbacks(items.flatMap(place => approvedPhotos(place.images, place.ref.place_id, place.ref.external_ref.provider_place_id)
        .flatMap(photo => photo.license_name && photo.license_url ? [{
          src: hero ? photo.url : photo.thumbnail_url || photo.url,
          landmark: place.name,
          source: photo.source_url,
          artist: photo.attribution,
          license: photo.license_name,
          licenseUrl: photo.license_url,
          changes: [photo.changes, "按封面比例裁切展示"].filter(Boolean).join(" · "),
        }] : [])));
    }).catch(() => {});
    return () => { active = false; };
  }, [city, hero, useFallback]);

  const photo = useFallback
    ? fallbacks[index]
    : { ...landmark, src: `/city-photos/${landmark.file}`, changes: "已缩放，按封面比例裁切展示" };
  if (!photo) return null;

  const portrait = portraitSrc === photo.src;
  return <figure className={`landmark-cover${hero ? " landmark-cover-hero" : ""}${portrait ? " landmark-cover-portrait" : ""}`}>
      <img key={photo.src} loading={hero ? "eager" : "lazy"} decoding="async" referrerPolicy="no-referrer"
        src={photo.src} alt={`${city} · ${photo.landmark}`}
        onLoad={({ currentTarget: image }) => {
          if (image.naturalHeight > image.naturalWidth) setPortraitSrc(photo.src);
        }}
        onError={() => useFallback ? setIndex(current => current + 1) : setLocalFailed(true)} />
      <details className="landmark-credit">
        <summary aria-label={`查看${photo.landmark}照片来源`}><Info size={15}/></summary>
        <div><a href={photo.source} target="_blank" rel="noreferrer">{photo.artist} · 原图</a>
          <a href={photo.licenseUrl} target="_blank" rel="noreferrer">{photo.license}</a>
          <small>{photo.changes}</small>
        </div>
      </details>
      <figcaption>{photo.landmark}</figcaption>
    </figure>;
}

export default function JourneyCityCover({ city, hero = false }: { city: string; hero?: boolean }) {
  const name = city.trim().replace(/市$/, "");
  const aliases: Readonly<Record<string, string>> = cityAliases;
  const key = Object.hasOwn(aliases, name) ? aliases[name] : name;
  return key ? <CityCover key={key} city={key} hero={hero} /> : null;
}
