import { useEffect, useState } from "react";
import { readPreferences, writePreferences, type TravelPreferences } from "./discoveryPreferences";

export function PreferencePanel({ onSaved, saveLabel = "保存探索偏好" }: { onSaved?: () => void; saveLabel?: string }) {
  const [value, setValue] = useState<TravelPreferences>({ version: "travel-preferences-v1", preferred_categories: [], interests: [] });
  const [interests, setInterests] = useState("");
  const [message, setMessage] = useState("");
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    readPreferences(controller.signal).then(pref => {
      setValue(pref); setInterests(pref.interests.join("，")); setReady(true);
    }).catch(error => { if (!controller.signal.aborted) setMessage(error.message); });
    return () => controller.abort();
  }, []);
  const save = async () => {
    setBusy(true); setMessage("");
    try {
      const body = { ...value, interests: interests.split(/[,，]/).map(term => term.trim()).filter(Boolean) };
      setValue(await writePreferences(body)); setMessage("偏好已保存，返回探索后会更新当前城市的推荐；住宿仍需明确选择类别。"); onSaved?.();
    } catch (error) { setMessage(error instanceof Error ? error.message : "保存失败，请重试。"); }
    finally { setBusy(false); }
  };
  return <section className="rxp-preferences" aria-label="显式旅行偏好"><h3>我的探索偏好</h3><p>只使用你在这里明确保存的选择，按地点名称与类别匹配排序，不推断饮食或住宿需求。</p>
    <div className="rxp-filter-row">{[["attraction", "风景名胜"], ["food", "餐饮美食"], ["lodging", "住宿"]].map(([key, label]) => <label key={key}><input type="checkbox" disabled={!ready} checked={value.preferred_categories.includes(key)} onChange={event => setValue({ ...value, preferred_categories: event.target.checked ? [...value.preferred_categories, key] : value.preferred_categories.filter(item => item !== key) })} />{label}</label>)}</div>
    <label>兴趣关键词（逗号分隔）<input aria-label="兴趣关键词" value={interests} disabled={!ready} onChange={event => setInterests(event.target.value)} placeholder="例如：博物馆，茶馆" /></label>
    <button className="rxp-secondary-action" type="button" disabled={!ready || busy} onClick={() => void save()}>{busy ? "正在保存" : saveLabel}</button>
    {message && <p role="status">{message}</p>}
  </section>;
}
