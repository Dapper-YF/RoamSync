import { render, screen, waitFor, fireEvent, cleanup, act, within } from "@testing-library/react";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NaturalAssistant } from "./NaturalAssistant";

const item = { id: "choice", kind: "selected", label: "玄武湖", place_id: null, source_ref: "user-original", decision_ref: "user-original", activity_id: null, day_date: null, start: null, end: null };
const base = { version: 7, trip: { id: "trip", title: "南京两日", destination: "南京市", start_date: "2026-11-07", end_date: "2026-11-08" }, days: [{ id: "day", date: "2026-11-07", activities: [], route_legs: [] }], items: [item] };
const session = { id: "session", trip_id: "trip", messages: [], pending_action: null, latest_run_id: null };
const mount = (path = "/arrangements/trip") => render(<MemoryRouter initialEntries={[path]}><Routes><Route path="/arrangements/:tripId" element={<NaturalAssistant />} /><Route path="/" element={<NaturalAssistant />} /></Routes></MemoryRouter>);
beforeEach(() => { localStorage.clear(); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

describe("natural assistant result boundary", () => {
  it('shows a dated whole-day creation preview without inventing clock times',async()=>{
    vi.stubGlobal('fetch',vi.fn(async(url:string)=>{
      if(!url.endsWith('/assistant/sessions'))throw Error(url);
      return new Response(JSON.stringify({...session,trip_id:null,pending_action:{id:'blank-preview',title:'三日打算',start_date:'2026-11-10',end_date:'2026-11-12',summary:'待核对',choices:[
        {kind:'blank_day',label:'第二天什么都不排',origin:'user_explicit',day_date:'2026-11-11',start:null,end:null},
        {kind:'free_window',label:'午后歇一会儿',origin:'user_explicit',day_date:'2026-11-10',start:'14:00:00',end:'15:30:00'},
      ]}}));
    }));
    mount('/');
    const preview=await screen.findByRole('region',{name:'待确认的创建信息'});
    const blank=within(preview).getByText('第二天什么都不排').closest('li')!;
    expect(blank).toHaveTextContent('整天留白 · 2026-11-11');
    expect(blank).not.toHaveTextContent(/00:00|23:59/);
    expect(within(preview).getByText('午后歇一会儿').closest('li')).toHaveTextContent('保留空闲 · 2026-11-10 14:00—15:30');
  });
  it("stops polling a terminal run instead of querying forever", async () => {
    vi.useFakeTimers();
    let reads = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/assistant/sessions")) return new Response(JSON.stringify({ ...session, latest_run_id: "finished" }));
      if (url.endsWith("/planning-runs/finished")) { reads++; return new Response(JSON.stringify({ id: "finished", status: "failed", error_message: "provider unavailable" })); }
      return new Response(JSON.stringify(base));
    }));
    await act(async () => { mount(); await vi.advanceTimersByTimeAsync(0); });
    expect(reads).toBe(1);
    expect(screen.getByRole('alert')).toHaveTextContent('暂时连不上 AI 服务');
    expect(screen.getByRole('alert')).not.toHaveTextContent('provider unavailable');
    await act(async () => { await vi.advanceTimersByTimeAsync(10000); });
    expect(reads).toBe(1);
  });
  it("shows the candidate's actual tradeoff before adoption", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/assistant/sessions")) return new Response(JSON.stringify({ ...session, latest_run_id: "run" }));
      if (url.endsWith("/planning-runs/run")) return new Response(JSON.stringify({ id: "run", status: "awaiting_confirmation" }));
      if (url.endsWith("/revision")) return new Response(JSON.stringify({ id: "revision", status: "pending", reason: "调整建议", proposed_snapshot: {
        activities: [{ candidate_id: "a", day_date: "2026-11-08", planned_start_time: "15:39:00", duration_minutes: 110,
          reason: "先保留14点预约，再去博物院，可以保留110分钟" }] }, validation_result: {} }));
      return new Response(JSON.stringify(base));
    }));
    mount();
    expect(await screen.findByText("先保留14点预约，再去博物院，可以保留110分钟")).toBeInTheDocument();
  });
  it("persists a page decision with the displayed version and reloads the common result", async () => {
    let current = base;
    const requests: { url: string; init?: RequestInit }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      requests.push({ url, init });
      if (url.endsWith("/assistant/sessions")) return new Response(JSON.stringify(session));
      if (init?.method === "PUT") { current = { ...base, version: 8, items: [{ ...item, kind: "optional" }] }; return new Response(JSON.stringify(current.items[0])); }
      return new Response(JSON.stringify(current));
    }));
    mount();
    fireEvent.click(await screen.findByRole("button", { name: "改为备选" }));
    await screen.findByText("备选 · 可以不去");
    const edit = requests.find(r => r.init?.method === "PUT");
    expect(JSON.parse(edit!.init!.body as string)).toMatchObject({ expected_version: 7, kind: "optional", place_id: null });
    expect(requests.filter(r => r.url.includes("planning-runs"))).toHaveLength(0);
    expect(await screen.findByText("已保存这项决定，其他时间没有重新安排。")).toBeInTheDocument();
  });

  it("shows a human conflict and never retries the stale edit automatically", async () => {
    const update = vi.fn();
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/assistant/sessions")) return new Response(JSON.stringify(session));
      if (init?.method === "PUT") { update(); return new Response(JSON.stringify({ detail: { code: "trip_version_conflict" } }), { status: 409 }); }
      return new Response(JSON.stringify(base));
    }));
    mount();
    fireEvent.click(await screen.findByRole("button", { name: "改为备选" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("本次操作没有覆盖它");
    expect(update).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("trip_version_conflict")).not.toBeInTheDocument();
  });

  it.each(["把玄武湖改成备选", "玄武湖还是备选，不要排进去"])("sends %s against the same displayed Trip and message identity", async (message) => {
    const messages: Record<string, unknown>[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/assistant/sessions")) return new Response(JSON.stringify(session));
      if (url.endsWith("/messages")) { messages.push(JSON.parse(init!.body as string)); return new Response(JSON.stringify(session)); }
      return new Response(JSON.stringify(base));
    }));
    mount();
    await screen.findByText("玄武湖");
    fireEvent.change(screen.getByLabelText("告诉助手你的问题或变化"), { target: { value: message } });
    await waitFor(() => expect(screen.getByRole("button", { name: "发送" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "发送" }));
    await waitFor(() => expect(messages).toHaveLength(1));
    const body = messages[0] as { message_id: string; context: { action_target: object } };
    expect(body.context.action_target).toMatchObject({ trip_id: "trip", expected_version: 7, operation: "edit_arrangement", authorization_message_id: body.message_id });
  });

  it("opens a free conversation without creating a Trip or a plan", async () => {
    const urls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string) => { urls.push(url); return new Response(JSON.stringify({ ...session, trip_id: null })); }));
    mount("/");
    await screen.findByText("先聊聊，也很好");
    await waitFor(() => expect(urls).toContain("/api/v1/assistant/sessions"));
    expect(urls.some(url => /\/trips|planning-runs/.test(url))).toBe(false);
  });
});

it('keeps legacy saved revisions concise without losing their protected acceptance',async()=>{
  const activities=Array.from({length:8},(_,i)=>({id:`a${i}`,place_id:`p${i}`,name:`地点${i}`,display_name:`地点${i}`,scheduled_time:'09:00',duration_minutes:60,version:1,schedule_locked:false,note:null}));
  vi.stubGlobal('fetch',vi.fn(async(url:string)=>{
    if(url.endsWith('/assistant/sessions'))return new Response(JSON.stringify({...session,latest_run_id:'run'}));
    if(url.endsWith('/planning-runs/run'))return new Response(JSON.stringify({id:'run',status:'awaiting_confirmation'}));
    if(url.endsWith('/planning-runs/run/revision'))return new Response(JSON.stringify({id:'revision',status:'pending',reason:'只调整第一站',proposed_snapshot:{activities:activities.map((a,i)=>({candidate_id:`c${i}`,replaces_activity_id:a.id,place_candidate_id:a.place_id,day_date:'2026-11-07',planned_start_time:i===0?'10:00':'09:00',duration_minutes:60}))},validation_result:{}}));
    return new Response(JSON.stringify({...base,days:[{id:'day',date:'2026-11-07',activities,route_legs:[]}]}));
  }));
  mount();
  const section=await screen.findByRole('region',{name:'局部调整建议'});
  expect(within(section).getAllByRole('listitem')).toHaveLength(1);
  expect(within(section).getByRole('button',{name:'采用这次调整'})).toBeDisabled();
});
