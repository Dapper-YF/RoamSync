import { useState } from "react";
import { MapPin, Search, ChevronRight, Pencil, Plus } from "lucide-react";
import { PlaceContentRepository } from "../data/placeContentRepository";
import type { DraftItem } from "../data/draftRepository";
import type { ExplorePlace } from "../domain/explore";
import { errorMessage } from "./journeyApi";

const api = new PlaceContentRepository();
export function DraftPlacePicker({ city, disabled, onPick, initialQuery = "" }: { city: string; disabled: boolean; onPick: (item: DraftItem) => void; initialQuery?: string }) {
  const [opened, setOpened] = useState(false);
  const [query, setQuery] = useState(initialQuery);
  const [places, setPlaces] = useState<ExplorePlace[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [searched, setSearched] = useState(false);
  async function search() {
    if (!query.trim()) return; setBusy(true); setError(""); setSearched(true);
    try { setPlaces((await api.search({ city, q: query.trim() })).items); }
    catch (e) { setError(errorMessage(e)); setPlaces([]); } finally { setBusy(false); }
  }
  const label = initialQuery ? "更换" + initialQuery + "的地点" : "添加地点";
  return <div className="journeys-place-picker">
    <button type="button" className={initialQuery ? "place-edit-icon" : "place-add"} title={label} aria-label={label} aria-expanded={opened} disabled={disabled}
      onClick={() => { if (!opened) { setQuery(initialQuery); setPlaces([]); setError(""); setSearched(false); } setOpened(!opened); }}>
      {initialQuery ? <Pencil size={15}/> : <><Plus size={16}/>添加地点</>}
    </button>
    {opened && <div className="journeys-picker-body">
      <label>在{city}搜索地点<span className="place-search-line"><input autoFocus disabled={disabled || busy} value={query} placeholder="输入地点名称"
        onChange={e => { setQuery(e.target.value); setSearched(false); setPlaces([]); setError(""); }} onKeyDown={e => { if (e.key === "Enter") { e.preventDefault(); void search(); } }} />
        <button type="button" title="搜索地点" aria-label="搜索地点" disabled={disabled || busy || !query.trim()} onClick={() => void search()}><Search size={16}/></button></span></label>
      {busy && <p role="status">正在搜索…</p>}{error && <p role="alert">{error}</p>}
      {searched && !busy && !error && !places.length && <p>没有匹配地点，可以换一个名称。原活动仍保留。</p>}
      {!busy && places.length>0 && <><small>选择一行即可采用，请核对地址。</small>
        {places.map(place => <button type="button" className="place-choice-row" key={place.id} data-place-id={place.id}
          disabled={disabled || place.freshness === "stale"} onClick={() => { onPick({ name: place.name, note: "", place_id: place.id, identity_status: "provider_confirmed" }); setOpened(false); }}>
          <MapPin size={16}/><span><strong>{place.name}</strong><small>{place.city} · {place.address || "地址暂缺"}</small>
          {(place.freshness === "stale" || place.rating != null || place.reference_cost_yuan != null) && <small>{[place.freshness === "stale" && "资料已过期", place.rating != null && "评分 " + place.rating, place.reference_cost_yuan != null && "参考 ¥" + place.reference_cost_yuan].filter(Boolean).join(" · ")}</small>}</span><ChevronRight size={16}/>
        </button>)}</>}
    </div>}
  </div>;
}
