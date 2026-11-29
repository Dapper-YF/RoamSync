import { CalendarDays, Compass, MapPin } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { AssistantComposer } from "../product/AssistantComposer";
import { AssistantWelcome } from "../product/AssistantWelcome";
import { useAccount } from "./AccountProvider";

export function GuestHome() {
  const account = useAccount()!;
  const [draft, setDraft] = useState("");
  return <main className="auth-guest-panel">
    <AssistantWelcome disabled={false} onPrompt={setDraft} />
    <AssistantComposer draft={draft} onChange={setDraft} formLabel="旅行问题"
      placeholder="输入你的旅行问题" onSubmit={() => account.requireLogin("登录后可发送这条旅行问题。", { draft })} />
    <div className="auth-example-actions">
      <Link to="/example"><CalendarDays size={16} /> 查看示例行程</Link>
      <Link to="/explore"><Compass size={16} /> 探索目的地</Link>
    </div>
  </main>;
}

export function ExampleJourney() {
  const account = useAccount();
  const days = [
    { date: "第 1 天", name: "沿湖慢走", stops: ["上午 · 湖滨步行街", "下午 · 杭州植物园", "傍晚 · 湖边休息"] },
    { date: "第 2 天", name: "茶园与古街", stops: ["上午 · 龙井村", "下午 · 河坊街", "傍晚 · 自由安排"] },
  ];
  return <main className="auth-guest-panel" aria-labelledby="example-journey-title">
    <p>杭州 · 示例行程</p>
    <h1 id="example-journey-title">周末两天，慢走杭州</h1>
    <p>这份只读行程用于体验日程安排，每天留有休息和调整时间。</p>
    <div className="auth-example-days">
      {days.map(day => <section key={day.date}><h2>{day.date} · {day.name}</h2>
        <ul>{day.stops.map(stop => <li key={stop}><MapPin size={16} aria-hidden="true" />{stop}</li>)}</ul>
      </section>)}
    </div>
    <div className="auth-example-actions"><Link to="/explore">继续探索</Link>
      {account && !account.state?.user
        ? <button type="button" className="auth-primary" onClick={() => account.requireLogin("登录后可创建自己的旅行计划。")}>登录</button>
        : <Link className="auth-primary" to="/drafts/new">创建自己的行程</Link>}
    </div>
  </main>;
}
