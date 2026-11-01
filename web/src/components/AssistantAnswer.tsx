import { useState, type ReactNode } from "react";
import { AssistantPlaceMap } from '../product/AssistantPlaceMap';
import type { AssistantSession } from '../domain/types';
export type AnswerSearch = { status: string; provider?: string; sources: { source_id?: string; place_id?: string; url: string; title: string; excerpt?: string; read_level?: "page_text" | "search_excerpt" | "provider_reference"; retrieved_at?: string }[]; images: { url: string; description: string; source_url: string; topic?: string; place_id?: string; usage_basis?: string; license_url?: string; license_name?: string; attribution?: string; changes?: string; file_id?: string; sha1?: string; match_evidence?: {basis:string;text:string} }[] };
export type AnswerPresentation = { version: 1; text_sha256: string; suppress_suggestions?:boolean; text_blocks: {id:string;markdown:string}[]; inserts: {after:string;type:'image'|'map';ref:string}[]; resources: Record<string, AnswerSearch['images'][number] | {cards:NonNullable<AssistantSession['messages'][number]['place_cards']>;semantics:'positions_only'}> };

function safeUrl(url: string) {
  try {
    const value = new URL(url);
    return value.protocol === "https:" && !value.username && !value.password && value.hostname.includes(".") && !/^(?:localhost|127\.|10\.|192\.168\.|169\.254\.)/.test(value.hostname) && !value.hostname.endsWith(".local");
  } catch { return false; }
}
function Text({ text, sources = [] }: { text: string; sources?: AnswerSearch["sources"] }) {
  return <>{text.split(/(\*\*[^*]+\*\*|\[\d+\])/g).map((part, n) => {
    if (/^\[\d+\]$/.test(part)) {
      const index = Number(part.slice(1, -1)) - 1;
      if (!sources[index]?.source_id || !safeUrl(sources[index].url)) return part;
      const source = sources[index];
      return <a key={n} className="assistant-evidence-link" href={source.url} title={`${source.title} · ${source.read_level === "page_text" ? "已读取正文" : source.read_level === "provider_reference" ? "高德参考信息" : "搜索摘要"}`} aria-label={`查看来源：${source.title}`} target="_blank" rel="noopener noreferrer">[{index + 1}]</a>;
    }
    return part.startsWith("**") && part.endsWith("**") ? <strong key={n}>{part.slice(2, -2)}</strong> : part;
  })}</>;
}

function Blocks({text,sources=[]}:{text:string;sources?:AnswerSearch['sources']}) {
  if (/^\s*(`{3,}|~{3,})/.test(text)) return <pre><code>{text.replace(/^\s*(?:`{3,}|~{3,})[^\n]*\n?/, '').replace(/\n?(?:`{3,}|~{3,})\s*$/, '')}</code></pre>;
  if (/^\s*>/.test(text)) return <blockquote><Blocks text={text.replace(/^\s*> ?/gm,'')} sources={sources}/></blockquote>;
  const lines=text.split(/\r?\n/), result:ReactNode[]=[];
  let paragraph:string[]=[];
  const flush=()=>{if(paragraph.length){result.push(<p key={result.length}><Text text={paragraph.join('\n')} sources={sources}/></p>);paragraph=[];}};
  const cells=(line:string)=>line.trim().replace(/^\||\|$/g,'').split('|').map(cell=>cell.trim());
  for(let i=0;i<lines.length;i++) {
    const line=lines[i];
    if(!line.trim()){flush();continue;}
    if(line.includes('|')&&i+1<lines.length&&/^\s*\|?\s*:?-{3,}/.test(lines[i+1])) {
      flush();const header=cells(line);i++;const rows:string[][]=[];
      while(i+1<lines.length&&lines[i+1].includes('|')&&lines[i+1].trim())rows.push(cells(lines[++i]));
      result.push(<div className="assistant-table" key={result.length}><table><thead><tr>{header.map((cell,n)=><th key={n}><Text text={cell} sources={sources}/></th>)}</tr></thead><tbody>{rows.map((row,n)=><tr key={n}>{header.map((_,column)=><td key={column}><Text text={row[column]||''} sources={sources}/></td>)}</tr>)}</tbody></table></div>);continue;
    }
    const bullet=/^\s*(?:[-*•]|\d+[.、)])\s+(.+)$/.exec(line);
    if(bullet){flush();const ordered=/^\s*\d/.test(line);const items:ReactNode[]=[];
      let match:RegExpExecArray|null=bullet;
      while(match){items.push(<li key={items.length}><Text text={match[1]} sources={sources}/></li>);const next=lines[i+1];if(!next||/^\s*\d/.test(next)!==ordered)break;match=/^\s*(?:[-*•]|\d+[.、)])\s+(.+)$/.exec(next);if(match)i++;}
      result.push(ordered?<ol key={result.length}>{items}</ol>:<ul key={result.length}>{items}</ul>);continue;
    }
    const heading=/^#{1,6}\s+(.+)$/.exec(line);
    if(heading){flush();result.push(<h3 key={result.length}><Text text={heading[1]} sources={sources}/></h3>);continue;}
    paragraph.push(line);
  }
  flush();return <>{result}</>;
}
export function SearchImage({ image, placeName }: { image: AnswerSearch["images"][number]; placeName?: string }) {
  const [failed, setFailed] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const reviewedLocal = image.usage_basis === "reviewed_commons_license" && /^\/api\/v1\/media\/place-images\/[a-z0-9-]+\.jpg$/.test(image.url) && !!image.license_url && safeUrl(image.license_url);
  const commons = (()=>{try {const u=new URL(image.url),s=new URL(image.source_url);return image.usage_basis==='commons_metadata_checked' && ['https://upload.wikimedia.org','https://thumb.wikimedia.org'].includes(u.origin) && u.pathname.startsWith('/wikipedia/commons/') && !u.search && !u.hash && !u.username && !u.password && s.origin==='https://commons.wikimedia.org' && s.pathname.startsWith('/wiki/File:') && !s.username && !s.password && /^https:\/\/creativecommons\.org\/(?:licenses\/(?:by|by-sa)\/(?:1\.0|2\.0|2\.5|3\.0|4\.0)|publicdomain\/zero\/1\.0)\/?$/.test(image.license_url||'') && !!image.attribution && !!image.file_id && !!image.sha1;}catch{return false;}})();
  if (failed || !(reviewedLocal || commons) || !safeUrl(image.source_url)) return null;
  const description = image.description.replace(/参考图\s*[·：:]?\s*/g, "");
  return <figure className={placeName ? "place-reference-photo" : "assistant-inline-photo"} style={loaded ? undefined : {display:"none"}}><a href={image.source_url} target="_blank" rel="noopener noreferrer"><img src={image.url} alt={description} loading="eager" referrerPolicy="no-referrer" onLoad={() => setLoaded(true)} onError={() => { setFailed(true); console.warn("RoamSync optional media: browser_resource_load_failed"); }} /></a>{placeName && <figcaption>{placeName} · 地点参考照片</figcaption>}<details className="assistant-photo-credit"><summary aria-label="图片来源与许可">ⓘ</summary><small>{image.attribution} · <a href={image.source_url} target="_blank" rel="noopener noreferrer">图片来源</a> · <a href={image.license_url} target="_blank" rel="noopener noreferrer">{image.license_name || "授权说明"}</a>{image.changes ? ` · ${image.changes}` : ""}<p>{commons ? '来源元数据校验' : '本地审核素材'} · 参考照片，不代表当前现场状态。</p></small></details></figure>;
}
export type AnswerVisuals = { status: string; images: AnswerSearch["images"]; requested?: boolean };
export function AssistantAnswer({ text, search, visuals, presentation }: { text: string; search?: AnswerSearch; visuals?: AnswerVisuals; presentation?:AnswerPresentation }) {
  const saved=presentation?.version===1 ? presentation : undefined;
  const paragraphs = saved ? saved.text_blocks.map(b=>b.markdown) : text.split(/\n\s*\n/);
  const usable = search?.status === "available" && search.sources.length > 0;
  const images = [...new Map([...(usable ? search.images : []), ...(visuals?.status === "available" ? visuals.images : [])]
    .filter(i => !i.topic || text.includes(i.topic) || (i.place_id && search?.sources.some(s => s.place_id === i.place_id)))
    .map(i => [i.url, i])).values()].slice(0, 3);
  const placements = new Map<number, AnswerSearch["images"][number]>();
  for (const image of saved ? [] : images) {
    const candidates = paragraphs.map((paragraph,index) => {
      const position = image.topic ? paragraph.indexOf(image.topic) : -1;
      return {index,score:position >= 0 ? (position < 12 ? 120 : 0) + Math.min(paragraph.length,180) : image.topic ? -1 : 0};
    }).filter(candidate=>candidate.score >= 0 && !placements.has(candidate.index)).sort((a,b)=>b.score-a.score||a.index-b.index);
    const target = candidates[0]?.index ?? (image.place_id && !placements.has(0) ? 0 : undefined);
    if (target !== undefined) placements.set(target,image);
  }
  return <div className="assistant-answer-content">
    {paragraphs.map((paragraph, n) => <div key={n} className="assistant-answer-block">
      {saved?.inserts.filter(i=>i.after===saved.text_blocks[n].id && i.type==='image').map(i=>{const resource=saved.resources[i.ref];return resource && !('cards' in resource) ? <SearchImage key={i.ref} image={resource}/> : null;})}
      <Blocks text={paragraph} sources={usable ? search.sources : []}/>
      {saved?.inserts.filter(i=>i.after===saved.text_blocks[n].id && i.type==='map').map(i=>{const resource=saved.resources[i.ref];return resource && 'cards' in resource ? <div className="assistant-answer-map" key={i.ref}><AssistantPlaceMap cards={resource.cards}/><small className="assistant-map-note">地点位置参考；点位图不代表路线或耗时已核实。</small></div> : null;})}
      {placements.has(n) && <SearchImage key={placements.get(n)!.url} image={placements.get(n)!} />}
    </div>)}
    {usable && <details className="ai-thinking"><summary>参考链接</summary><ul>{search.sources.filter(s => safeUrl(s.url)).map((s, index) => <li key={s.source_id || s.url}><a href={s.url} target="_blank" rel="noopener noreferrer">[{index + 1}] {s.title || "查看来源"}</a>{s.read_level && <small> · {s.read_level === "page_text" ? "已读取正文" : s.read_level === "provider_reference" ? "高德参考信息" : "仅搜索摘要"}</small>}</li>)}</ul></details>}
    {search?.status === "unavailable" && <p className="travel-assistant-status">这次联网搜索暂不可用，可以稍后重试。</p>}
    {visuals?.requested && visuals.status === "unavailable" && <p className="travel-assistant-status">暂无适合展示的审核图片，文字内容已保留。</p>}
  </div>;
}
