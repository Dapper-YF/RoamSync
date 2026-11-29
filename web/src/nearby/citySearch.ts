import AMapLoader from "@amap/amap-jsapi-loader";
import type { ExplorePoint } from "../domain/explore";
import cityRecords from "./cities.json";
import { wgs84ToGcj02 } from "./state";

type City = (typeof cityRecords)[number];
const citiesById = new Map(cityRecords.map(city => [city.id, city]));
const popularIds = ["3601", "3201", "4501", "310000", "110000", "3301"];
const prefixPriority = ["3201", "3601", "4501", "3206", "4113", "5113"];
export const defaultCity = citiesById.get("3601")!;

function normalize(input: string) {
  return input.normalize("NFKD").toLowerCase().replace(/[\p{M}\p{P}\s]/gu, "");
}

const cityIndex = cityRecords.map(city => ({
  city,
  aliases: [...new Set([city.name, city.official, city.en, city.en + " City"].map(normalize))],
  districts: city.districts.map(name => ({
    name,
    full: normalize(name),
    short: normalize(name.replace(/[区县市旗]$/u, "")),
  })),
  region: normalize(city.region),
}));

export function citySuggestions(input: string) {
  const query = normalize(input).replace(/^中国|(?:china|中国|prc)$/gu, "");
  if (!query) return popularIds.map(id => ({ city: citiesById.get(id)!, rank: 0, district: "" }));
  const matches = cityIndex.flatMap(({ city, aliases, districts, region }) => {
    let rank = 0;
    let district = "";
    const shortRegion = region.replace(/省$/u, "");
    for (const alias of aliases) {
      if (query === alias || [region, shortRegion].some(prefix => query === prefix + alias || query === alias + prefix)) {
        rank = Math.max(rank, 110);
      }
      if (query !== alias && query.startsWith(alias)) {
        const suffix = query.slice(alias.length);
        const area = districts.find(item => suffix === item.full || suffix === item.short);
        if (area) {
          rank = 120;
          district = area.name;
        }
      }
      if (alias.startsWith(query)) rank = Math.max(rank, 65);
      else if (alias.includes(query)) rank = Math.max(rank, 35);
    }
    if (rank < 100) {
      const area = districts.find(item => query === item.full || (query.length >= 2 && query === item.short));
      if (area) {
        rank = 100;
        district = area.name;
      }
    }
    return rank ? [{ city, rank, district }] : [];
  });
  const hasExact = matches.some(item => item.rank >= 100);
  const priority = (id: string) => (prefixPriority.indexOf(id) + 1) || Infinity;
  return matches
    .filter(item => !hasExact || item.rank >= 100)
    .sort((a, b) => b.rank - a.rank || priority(a.city.id) - priority(b.city.id) || a.city.name.localeCompare(b.city.name, "zh-CN"))
    .slice(0, 8);
}

export const cityByName = (name: string) => cityRecords.find(city => city.official === name || city.name === name);
export const cityPoint = (city: City) => wgs84ToGcj02(city.lng, city.lat);

interface GeocodeAddress {
  addressComponent?: { city?: string; province?: string; adcode?: string };
}

export async function locateCity(point: ExplorePoint) {
  const key = import.meta.env.VITE_AMAP_WEB_KEY?.trim();
  const securityCode = import.meta.env.VITE_AMAP_SECURITY_CODE?.trim();
  if (!key || !securityCode) throw Error("暂时无法识别定位城市，请手动选城。");
  window._AMapSecurityConfig = { securityJsCode: securityCode };
  const { Geocoder } = await AMapLoader.load({ key, version: "2.0", plugins: ["AMap.Geocoder"] }) as {
    Geocoder: new () => {
      getAddress: (coords: [number, number], done: (status: string, result: { regeocode?: GeocodeAddress }) => void) => void;
    };
  };
  const failure = "未能识别所在城市，请重试或手动选城。";
  return new Promise<string>((resolve, reject) => {
    const timer = window.setTimeout(() => reject(Error(failure)), 8000);
    new Geocoder().getAddress([point.longitude, point.latitude], (status, result) => {
      window.clearTimeout(timer);
      const address = status === "complete" ? result?.regeocode?.addressComponent : undefined;
      if (!address) return reject(Error(failure));
      const code = address.adcode?.slice(0, 4);
      const city = code && (citiesById.get(code) || citiesById.get(code.slice(0, 2) + "0000"));
      const name = (city ? city.official : "") || address.city || address.province;
      if (typeof name === "string" && name.trim()) resolve(name);
      else reject(Error(failure));
    });
  });
}
