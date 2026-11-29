import { ArrowUpRight, ChevronRight, Plane } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import sea from "./assets/starter-sea.webp";
import kyoto from "./assets/starter-kyoto.webp";
import nature from "./assets/starter-nature.webp";
import fuji from "./assets/starter-fuji.webp";
import osaka from "./assets/starter-osaka.webp";

const starterSets = [
  [
    { label: "去海边放松", photo: sea, prompt: "帮我找个适合放松的海边目的地。" },
    { label: "探索古城", photo: kyoto, prompt: "有哪些适合慢慢逛的古城？" },
    { label: "亲近大自然", photo: nature, prompt: "推荐几处适合周末去的自然景区。" },
  ],
  [
    { label: "周末两日游", photo: fuji, prompt: "帮我规划一个轻松的周末两日游。" },
    { label: "寺院与园林", photo: kyoto, prompt: "想去看看寺院和园林，有什么好去处？" },
    { label: "街头美食", photo: osaka, prompt: "想安排一次以街头小吃为主的旅行。" },
  ],
];

export function AssistantMobileInspiration({ onPrompt }: { onPrompt: (prompt: string) => void }) {
  return <section className="v6-chat-mobile-inspiration" aria-label="旅行灵感">
    <div><h2>旅行灵感</h2><Link to="/explore">探索更多 <ArrowUpRight size={13} /></Link></div>
    <div>
      <button type="button" onClick={() => onPrompt("京都有哪些值得去的地方？")}><img src={kyoto} alt="" />京都</button>
      <button type="button" onClick={() => onPrompt("圣托里尼适合怎么玩？")}><img src={sea} alt="" />圣托里尼</button>
    </div>
  </section>;
}

export function AssistantWelcome({ place, trip, day, disabled, onPrompt }: {
  place?: string;
  trip?: boolean;
  day?: string;
  disabled: boolean;
  onPrompt: (prompt: string) => void;
}) {
  const [setIndex, setSetIndex] = useState(0);
  const contextual = !!(place || trip);
  return <div className="travel-assistant-welcome v6-chat-welcome">
    {!contextual && <span className="v6-chat-flight" aria-hidden="true">
      <svg viewBox="0 0 168 84" fill="none"><path d="M4 72c30-6 44-25 65-23 13 1 28 10 36-2 6-8-1-23-12-20-14 4-14 27 4 27 22-1 38-15 55-34" stroke="currentColor" strokeWidth="1.2" strokeDasharray="3 3" /></svg>
      <Plane size={29} fill="currentColor" strokeWidth={1.25} />
    </span>}
    <h1>{place ? `关于${place}，想聊些什么？`
      : trip ? `想怎样调整${day || "这趟旅行"}？`
      : <><span className="v6-chat-desktop-welcome">你好！<br />想去哪儿玩？</span><span className="v6-chat-mobile-welcome">计划你的<br />下一趟旅行</span></>}</h1>
    <p>{trip ? "告诉我想保留什么、哪里想轻松一点。我会先准备候选，采用后才保存。" : place ? "说说你的旅行想法，我来帮你规划行程。" : <>
      <span className="v6-chat-desktop-welcome">说说你的旅行想法，我来帮你规划行程。</span>
      <span className="v6-chat-mobile-welcome">你的 AI 旅行助手</span>
    </>}</p>
    <div className="travel-assistant-prompts">
      {contextual ? (place
        ? ["这个地方适合怎样的旅行者？", "游览前需要了解什么？"]
        : ["请把这一天安排得轻松一点，保留预约和留白，先给候选。", "说明这一天已保存的安排，不修改。"]
      ).map(prompt => (
        <button key={prompt} type="button" disabled={disabled} onClick={() => onPrompt(prompt)}>{prompt}<ArrowUpRight size={14} /></button>
      )) : <>
        {starterSets[setIndex].map(item => (
          <button key={item.label} type="button" disabled={disabled} onClick={() => onPrompt(item.prompt)}>
            <img src={item.photo} alt="" width="36" height="36" />{item.label}
          </button>
        ))}
        <button
          type="button"
          className="v6-chat-more-prompts"
          aria-label="更多旅行灵感"
          onClick={() => setSetIndex((setIndex + 1) % starterSets.length)}
        ><ChevronRight size={16} /></button>
      </>}
    </div>
  </div>;
}
