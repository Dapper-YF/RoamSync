import { appStorage } from "../auth/runtime";
import {useEffect, useState} from "react";
import {Check, Compass} from "lucide-react";
import {readPreferences, writePreferences, type TravelPreferences} from "./discoveryPreferences";
import "./PreferencePanel.css";

const themes = [
  ["摄影","街头光影","photography","#eacdb0"],["音乐","街区与现场","music","#ddd0e7"],
  ["博物馆","展柜里的故事","museum","#d0dbcf"],["建筑","抬头看城市","architecture","#e6cdba"],
  ["地方美食","菜场与小馆","food","#eed7af"],["徒步","用脚步丈量","hiking","#d4ddbc"],
  ["茶馆","留一段慢时光","tea","#d9ccb7"],["自然","湖畔与山林","nature","#c3d8ce"],
] as const;
const onboardKey = "roamsync.local-owner.interest-welcome.v1";
export function InterestWelcome() {
  const [show,setShow]=useState(false);
  useEffect(()=>{try{if(appStorage("local").getItem(onboardKey))return;}catch{return;}
    const c=new AbortController();readPreferences(c.signal).then(p=>{if(!c.signal.aborted&&!p.interests.length&&!p.preferred_categories.length)setShow(true);}).catch(()=>{});return()=>c.abort();},[]);
  function close(){try{appStorage("local").setItem(onboardKey,"done");}catch{/* private browsing */}setShow(false);}
  return show ? <aside className="interest-welcome" aria-label="首次旅行兴趣选择"><PreferencePanel welcome onSaved={close} onSkip={close} saveLabel="选好了，开始旅行"/></aside> : null;
}
export function PreferencePanel({onSaved, onSkip, welcome=false, saveLabel="保存旅行偏好"}:{onSaved?:()=>void;onSkip?:()=>void;welcome?:boolean;saveLabel?:string}) {
  const [value,setValue]=useState<TravelPreferences>(),[terms,setTerms]=useState(""),[message,setMessage]=useState(""),[busy,setBusy]=useState(false);
  const [initial,setInitial]=useState<TravelPreferences>();
  useEffect(()=>{const c=new AbortController();readPreferences(c.signal).then(p=>{if(!c.signal.aborted){setValue(p);setInitial(p);setTerms(p.interests.join("，"));}}).catch(e=>{if(!c.signal.aborted)setMessage(e.message);});return()=>c.abort();},[]);
  const selected=Array.from(new Set(terms.split(/[,，、]/).map(s=>s.trim()).filter(Boolean)));
  function toggle(term:string){if(selected.includes(term))setTerms(selected.filter(s=>s!==term).join("，"));else if(selected.length<8)setTerms([...selected,term].join("，"));else setMessage("最多保留八项兴趣，请先取消一项。");}
  async function save(){if(!value||!initial)return;if(selected.length>8||selected.some(t=>t.length>30)){setMessage("最多八项兴趣，每项不超过30字。");return;}
    setBusy(true);setMessage("");try{
      const latest=await readPreferences();
      const merge=(current:string[],before:string[],after:string[])=>Array.from(new Set([...current.filter(s=>!before.includes(s)||after.includes(s)),...after.filter(s=>!before.includes(s))]));
      const interests=merge(latest.interests,initial.interests,selected);
      if(interests.length>8)throw Error("聊天中有新的兴趣；请刷新后选择最多八项。");
      const saved=await writePreferences({...latest,preferred_categories:merge(latest.preferred_categories,initial.preferred_categories,value.preferred_categories),interests});
      setValue(saved);setInitial(saved);setTerms(saved.interests.join("，"));setMessage("旅行偏好已保存。");onSaved?.();
    }catch(e){setMessage(e instanceof Error?e.message:"保存失败，请重试。");}finally{setBusy(false);}
  }
  return <section className="rxp-preferences interest-panel" aria-label="旅行兴趣">
    <div className="interest-heading"><div><small><Compass size={14}/> TRAVEL INTERESTS</small><h2>{welcome?"旅行时，你喜欢做什么？":"喜欢的体验"}</h2></div>{welcome&&<button onClick={onSkip}>先跳过</button>}</div>
    <p>选几件出门时喜欢做的事。聊天中明确说过的个人兴趣也会显示在这里，你可以随时修改。</p>
    <div className="interest-grid">{themes.map(([term,caption,photo,tone])=><button type="button" key={term} aria-pressed={selected.includes(term)} disabled={!value||busy} onClick={()=>toggle(term)}>
      <span className="interest-art" style={{backgroundColor:tone}}><img src={`${import.meta.env.BASE_URL}interest-photos/${photo}.webp`} alt="" width={480} height={300}/>{selected.includes(term)&&<i><Check size={13}/></i>}</span>
      <strong>{term}</strong><small>{caption}</small></button>)}</div>
    <label>我的兴趣（最多八项）<input aria-label="兴趣关键词" disabled={!value||busy} value={terms} onChange={e=>setTerms(e.target.value)} placeholder="也可以写自己的兴趣，用逗号分开"/></label>
    {!welcome&&<fieldset><legend>探索时优先显示</legend><div className="rxp-filter-row">{[["attraction","风景名胜"],["food","餐饮美食"],["lodging","住宿"]].map(([key,label])=><label key={key}><input type="checkbox" disabled={!value||busy} checked={!!value?.preferred_categories.includes(key)} onChange={e=>value&&setValue({...value,preferred_categories:e.target.checked?[...value.preferred_categories,key]:value.preferred_categories.filter(s=>s!==key)})}/>{label}</label>)}</div></fieldset>}
    <button className="interest-save" disabled={!value||busy} onClick={()=>void save()}>{busy?"正在保存…":saveLabel}</button>{message&&<p role="status">{message}</p>}
  </section>;
}
