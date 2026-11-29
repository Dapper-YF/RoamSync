import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Link, MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import type { ExplorePlace, ExploreRepository } from "../domain/explore";
import type { AssistantSession } from "../domain/types";
import { AssistantPage, TravelAssistantProvider, useTravelAssistant } from "./TravelAssistant";

const place: ExplorePlace = { id: "amap:B001", provider: "amap", provider_place_id: "B001", name: "西湖", city: "杭州市", address: "西湖区龙井路", category: "sight", location: { longitude: 120.1, latitude: 30.2, coordinate_system: "gcj02" }, rating: null, reference_cost_yuan: null, price_status: "unknown", photos: [], source_url: "https://amap.com", retrieved_at: "2026-10-15T00:00:00Z", description: null, phone: null };
const session = (tripId?: string): AssistantSession => ({ id: tripId ? "trip-session" : "global-session", trip_id: tripId ?? null, messages: [], latest_run_id: null, pending_action: null });
const explore = () => ({ search: vi.fn().mockResolvedValue({ items: [place], source: "amap", fetched_at: "today" }), detail: vi.fn(), favorites: vi.fn(), favorite: vi.fn(), route: vi.fn() } satisfies ExploreRepository);

function Controls() {
  const { openAssistant } = useTravelAssistant();
  return <><button onClick={() => openAssistant({ places: [{...place,id:"00000000-0000-0000-0000-000000000001"}], city:"杭州市", prompt:"只讨论这一个选中地点，先确认日期和交通，不要保存。", sendImmediately:true })}>筹划选中收藏</button><button onClick={() => openAssistant()}>打开助手</button><button onClick={() => openAssistant({ tripId: "trip-1" })}>聊行程</button><button onClick={() => openAssistant({ place })}>聊地点</button><Link to="/elsewhere">切换页面</Link></>;
}
function setup(initial = "/assistant", repository = { getAssistantSession: vi.fn(async (tripId?: string) => session(tripId)) }, exploreRepository = explore()) {
  render(<MemoryRouter initialEntries={[initial]}><TravelAssistantProvider tripRepository={repository} exploreRepository={exploreRepository}><Controls /><Routes><Route path="/assistant" element={<AssistantPage />} /><Route path="*" element={<div>另一个页面</div>} /></Routes></TravelAssistantProvider></MemoryRouter>);
  return { repository, exploreRepository };
}
function doneResponse(next: AssistantSession) {
  return new Response(`data: ${JSON.stringify({ type: "done", session: next })}\n\n`, { headers: { "Content-Type": "text/event-stream" } });
}
afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs(); sessionStorage.clear(); localStorage.clear(); });

it.each([200, 404, 422])("recovers a cached home conversation after response %s", async (status) => {
  vi.stubEnv("VITE_DISCOVERY_PRODUCT", "true");
  vi.stubEnv("VITE_ROAMSYNC_ACCOUNTS", "false");
  const key = "roamsync.assistant.session.global";
  localStorage.setItem(key, "previous-session");
  const fresh = { ...session(), id: "fresh-session" };
  const requests: Array<{ session_id?: string; trip_id?: string | null; new_session?: boolean }> = [];
  const fetcher = vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith("/messages/stream")) return doneResponse(fresh);
    const payload = JSON.parse(String(init?.body));
    requests.push(payload);
    if (!payload.session_id) return Response.json(fresh);
    return status === 200
      ? Response.json({ ...session("saved-trip"), id: "previous-session" })
      : Response.json({ detail: "旧会话不可用" }, { status });
  });
  vi.stubGlobal("fetch", fetcher);
  setup();
  fireEvent.change(screen.getByRole("textbox", { name: "告诉助手你的旅行想法" }), { target: { value: "苏州适合慢游吗" } });
  await waitFor(() => expect(localStorage.getItem(key)).toBe("fresh-session"));
  expect(requests).toEqual([{ session_id: "previous-session", trip_id: null }, { trip_id: null, new_session: true }]);
  fireEvent.click(screen.getByRole("button", { name: "发送消息" }));
  await waitFor(() => expect(fetcher.mock.calls.some(([url]) => url.endsWith("/fresh-session/messages/stream"))).toBe(true));
});

it.each([[403, "当前页面地址未获服务器许可"], [500, "HTTP 500"]])("surfaces session request failures with status %s", async (status, message) => {
  vi.stubEnv("VITE_DISCOVERY_PRODUCT", "true");
  vi.stubEnv("VITE_ROAMSYNC_ACCOUNTS", "false");
  const key = "roamsync.assistant.session.global";
  localStorage.setItem(key, "previous-session");
  const fetcher = vi.fn(async () => status === 403
    ? Response.json({ detail: { code: "origin_denied" } }, { status })
    : new Response("Internal Server Error", { status }));
  vi.stubGlobal("fetch", fetcher);
  setup();
  expect(await screen.findByRole("alert")).toHaveTextContent(message);
  expect(fetcher).toHaveBeenCalledTimes(1);
  expect(localStorage.getItem(key)).toBe("previous-session");
});

it.each(['rejected','interrupted','replacement','disconnect'])('removes only current preview on %s',async(mode)=>{
  let channel!:ReadableStreamDefaultController<Uint8Array>;let mid='';
  vi.stubGlobal('fetch',vi.fn(async(_url:RequestInfo|URL,init?:RequestInit)=>{
    mid=JSON.parse(String(init?.body)).message_id;
    return new Response(new ReadableStream({start(c){channel=c;}}),{headers:{'Content-Type':'text/event-stream'}});
  }));
  const summary='苏州园林、古街与水巷的形态本身适合步行慢游，节奏可由自己掌握。';
  const original={...session(),messages:[{id:'old',user:'之前',assistant:'已提交的历史正文',
    companion_result:{response_text:'已提交的历史正文',analysis_summary:summary,goal_type:'travel_chat',status:'completed' as const,
      suggestions:[],resolved_suggestion_refs:[],runtime_trace:[]}}]};
  setup('/assistant',{getAssistantSession:vi.fn().mockResolvedValue(original)});
  fireEvent.change(await screen.findByRole('textbox',{name:'告诉助手你的旅行想法'}),{target:{value:'苏州慢游'}});
  fireEvent.click(screen.getByRole('button',{name:'发送消息'}));
  await waitFor(()=>expect(channel).toBeDefined());
  const send=(e:unknown)=>act(()=>channel.enqueue(new TextEncoder().encode(`data: ${JSON.stringify(e)}\n\n`)));
  send({type:'preview',delta:'暂时可读的生成内容。'});
  await screen.findByText('暂时可读的生成内容。');
  expect(screen.queryByText('正在生成，内容尚未确认')).toBeNull();
  expect(screen.queryByText('公开说明')).toBeNull();
  expect(screen.queryByText(summary)).toBeNull();
  if(mode==='disconnect')await act(async()=>channel.close());
  else {
    if(mode!=='replacement')send({type:'preview_end',state:mode});
    const final={...original,messages:[...original.messages,{id:mid,user:'苏州慢游',assistant:'最终权威结果',dialogue_status:'complete'}]};
    send({type:'session_update',phase:'answer',session:final});send({type:'done',session:final});
    await screen.findByText('最终权威结果');
  }
  await waitFor(()=>expect(screen.queryByText('暂时可读的生成内容。')).toBeNull());
  expect(screen.getByText('已提交的历史正文')).toBeVisible();
});

it('retracts a preview on reset and preserves the same message node through committed snapshots and done', async()=>{
  let channel!:ReadableStreamDefaultController<Uint8Array>;let mid='';
  vi.stubGlobal('fetch',vi.fn(async(_url:RequestInfo|URL,init?:RequestInit)=>{
    mid=JSON.parse(String(init?.body)).message_id;
    return new Response(new ReadableStream({start(c){channel=c;}}),{headers:{'Content-Type':'text/event-stream'}});
  }));
  setup();
  fireEvent.change(await screen.findByRole('textbox',{name:'告诉助手你的旅行想法'}),{target:{value:'慢游'}});
  fireEvent.click(screen.getByRole('button',{name:'发送消息'}));
  await waitFor(()=>expect(channel).toBeDefined());
  const send=(event:unknown)=>act(()=>channel.enqueue(new TextEncoder().encode(`data: ${JSON.stringify(event)}\n\n`)));
  send({type:'preview',delta:'应该撤销的正文。'});
  await screen.findByText('应该撤销的正文。');
  const node=document.querySelector(`[data-message-id="${mid}"]`);
  send({type:'reset'});
  await waitFor(()=>expect(screen.queryByText('应该撤销的正文。')).toBeNull());
  const committed={...session(),messages:[{id:mid,user:'慢游',assistant:'已经校验的正文。',dialogue_status:'complete'}]};
  send({type:'session_update',phase:'answer',session:committed,session_id:session().id,message_id:mid});
  await screen.findByText('已经校验的正文。');
  expect(document.querySelector(`[data-message-id="${mid}"]`)).toBe(node);
  const paragraph=screen.getByText('已经校验的正文。');
  send({type:'done',session:committed,session_id:session().id,message_id:mid});
  await waitFor(()=>expect(screen.queryByRole('button',{name:'停止生成'})).toBeNull());
  expect(screen.getByText('已经校验的正文。')).toBe(paragraph);
  expect(document.querySelectorAll(`[data-message-id="${mid}"]`)).toHaveLength(1);
});

it('ignores a foreign message snapshot while the current stream is still open',async()=>{
  let channel!:ReadableStreamDefaultController<Uint8Array>;let mid='';
  vi.stubGlobal('fetch',vi.fn(async(_url:RequestInfo|URL,init?:RequestInit)=>{
    mid=JSON.parse(String(init?.body)).message_id;
    return new Response(new ReadableStream({start(c){channel=c;}}),{headers:{'Content-Type':'text/event-stream'}});
  }));
  setup();fireEvent.change(await screen.findByRole('textbox',{name:'告诉助手你的旅行想法'}),{target:{value:'本次'}});
  fireEvent.click(screen.getByRole('button',{name:'发送消息'}));await waitFor(()=>expect(channel).toBeDefined());
  act(()=>channel.enqueue(new TextEncoder().encode(`data: ${JSON.stringify({type:'session_update',phase:'answer',message_id:'old',
    session:{...session(),messages:[{id:mid,user:'旧问题',assistant:'旧事件污染'}]}})}\n\n`)));
  expect(screen.queryByText('旧事件污染')).toBeNull();
  act(()=>channel.enqueue(new TextEncoder().encode(`data: ${JSON.stringify({type:'done',session:{...session(),messages:[{id:mid,user:'本次',assistant:'本次正文'}]}})}\n\n`)));
  await screen.findByText('本次正文');
});

it('keeps a reader above the bottom when a final answer replaces the pending receipt',async()=>{
  let channel!:ReadableStreamDefaultController<Uint8Array>;let mid='';
  vi.stubGlobal('fetch',vi.fn(async(_url:RequestInfo|URL,init?:RequestInit)=>{
    mid=JSON.parse(String(init?.body)).message_id;
    return new Response(new ReadableStream({start(c){channel=c;}}),{headers:{'Content-Type':'text/event-stream'}});
  }));
  const original=HTMLElement.prototype.scrollIntoView,scroll=vi.fn();
  HTMLElement.prototype.scrollIntoView=scroll;
  try {
    setup();
    fireEvent.change(await screen.findByRole('textbox',{name:'告诉助手你的旅行想法'}),{target:{value:'继续'}});
    fireEvent.click(screen.getByRole('button',{name:'发送消息'}));
    await waitFor(()=>expect(channel).toBeDefined());
    await act(()=>new Promise(resolve=>requestAnimationFrame(resolve)));
    const area=document.querySelector('.travel-assistant-messages')!;
    Object.defineProperties(area,{scrollHeight:{value:1200},clientHeight:{value:400},scrollTop:{value:800,writable:true}});
    fireEvent.scroll(area);area.scrollTop=300;fireEvent.scroll(area);scroll.mockClear();
    await act(async()=>channel.enqueue(new TextEncoder().encode(`data: ${JSON.stringify({type:'done',session:{...session(),messages:[{id:mid,user:'继续',assistant:'完成的长回答'}]}})}\n\n`)));
    await screen.findByText('完成的长回答');
    expect(scroll).not.toHaveBeenCalled();
    expect(area.scrollTop).toBe(300);
  } finally { HTMLElement.prototype.scrollIntoView=original; }
});

it('rereads a binding conflict without automatically replaying the modification', async () => {
  const failed = {...session(), messages:[{id:'conflict', user:'第二天增加一处', assistant:'页面候选已变化',
    execution_summary:{version:1,correlation_id:'conflict',answer_status:'failed' as const},
    read_tools:{write_result:{status:'not_applied',reason:'candidate_binding_changed'}}}]};
  const fetcher = vi.fn(async()=>new Response(JSON.stringify(failed)));
  vi.stubGlobal('fetch',fetcher);
  setup('/assistant',{getAssistantSession:vi.fn().mockResolvedValue(failed)});
  await userEvent.click(await screen.findByRole('button',{name:'重新读取候选'}));
  await waitFor(()=>expect(fetcher).toHaveBeenCalledOnce());
  expect(fetcher.mock.calls[0]).toBeDefined();
  expect(screen.queryByRole('button',{name:'重试回答'})).toBeNull();
  expect(screen.getByRole('textbox',{name:'告诉助手你的旅行想法'})).toHaveValue('第二天增加一处');
});

it('does not replace the active trip conversation with a late global reply', async () => {
  let finish!: (response:Response)=>void;
  vi.stubGlobal('fetch',vi.fn(()=>new Promise<Response>(resolve=>{finish=resolve})));
  setup();
  const input = await screen.findByRole('textbox',{name:'告诉助手你的旅行想法'});
  fireEvent.change(input,{target:{value:'原对话的问题'}});
  fireEvent.click(screen.getByRole('button',{name:'发送消息'}));
  await waitFor(()=>expect(finish).toBeDefined());
  fireEvent.click(screen.getByRole('button',{name:'聊行程'}));
  await act(async()=>{finish(doneResponse({...session(),messages:[{id:'late',user:'原对话的问题',assistant:'旧对话迟到结果'}]}));});
  expect(screen.queryByText('旧对话迟到结果')).toBeNull();
  await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'打开助手'}));});
  expect(screen.queryByText('旧对话迟到结果')).toBeNull();
});

it('rejects a completed response for another session', async () => {
  vi.stubGlobal('fetch',vi.fn(async()=>doneResponse({...session(),id:'other-session',
    messages:[{id:'foreign',user:'问题',assistant:'不属于当前对话的回答'}]})));
  setup();
  fireEvent.change(await screen.findByRole('textbox',{name:'告诉助手你的旅行想法'}),{target:{value:'问题'}});
  fireEvent.click(screen.getByRole('button',{name:'发送消息'}));
  await screen.findByText('返回的对话不匹配，请重新读取当前状态。');
  expect(screen.queryByText('不属于当前对话的回答')).toBeNull();
});

it("starts an isolated new chat without deleting the prior messages", async () => {
  vi.stubEnv("VITE_DISCOVERY_PRODUCT", "true");
  const old = {...session(),messages:[{id:"old",user:"旧条件",assistant:"旧对话内容",context:{version:"assistant-context-v1",topic_id:"old-topic"}}]};
  const fresh = {...session(),id:"fresh-session",messages:[]};
  localStorage.setItem("roamsync.discovery.topic","old-topic");
  const fetcher=vi.fn(async (_url:RequestInfo|URL,init?:RequestInit)=>new Response(JSON.stringify(JSON.parse(String(init?.body||"{}" )).new_session ? fresh : old),{headers:{"Content-Type":"application/json"}}));
  vi.stubGlobal("fetch",fetcher);
  setup();
  await screen.findByText("旧对话内容");
  await userEvent.click(screen.getByRole("button",{name:"新对话"}));
  await waitFor(()=>expect(localStorage.getItem("roamsync.assistant.session.global")).toBe("fresh-session"));
  expect(screen.queryByText("旧对话内容")).toBeNull();
  expect(localStorage.getItem("roamsync.discovery.topic")).not.toBe("old-topic");
  expect(old.messages).toHaveLength(1);
  expect(fetcher.mock.calls.some(([,init])=>JSON.parse(String(init?.body||"{}" )).new_session)).toBe(true);
});

it("enables composing only after a slow new conversation finishes loading", async () => {
  vi.stubEnv("VITE_DISCOVERY_PRODUCT", "true");
  const old = { ...session(), messages: [{ id: "old", user: "旧问题", assistant: "旧对话内容" }] };
  const fresh = { ...session(), id: "fresh-session", messages: [] };
  let finishNewConversation!: (response: Response) => void;
  const fetcher = vi.fn(async (_url: RequestInfo | URL, init?: RequestInit) => {
    if (JSON.parse(String(init?.body || "{}")).new_session) {
      return new Promise<Response>(resolve => { finishNewConversation = resolve; });
    }
    return new Response(JSON.stringify(old), { headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", fetcher);
  setup();
  await screen.findByText("旧对话内容");
  const input = screen.getByRole("textbox", { name: "告诉助手你的旅行想法" });
  await waitFor(() => expect(input).toBeEnabled());
  await userEvent.click(screen.getByRole("button", { name: "新对话" }));
  await waitFor(() => expect(finishNewConversation).toBeDefined());

  expect(input).toBeDisabled();
  await userEvent.type(input, "加载时的文字");
  expect(input).toHaveValue("");
  await act(async () => finishNewConversation(new Response(JSON.stringify(fresh), {
    headers: { "Content-Type": "application/json" },
  })));

  await waitFor(() => expect(input).toBeEnabled());
  await userEvent.type(input, "想先聊聊苏州");
  expect(input).toHaveValue("想先聊聊苏州");
  expect(screen.getByRole("button", { name: "发送消息" })).toBeEnabled();
  expect(localStorage.getItem("roamsync.assistant.session.global")).toBe("fresh-session");
});

it("retries a persisted failed answer with a new message id and retains its diagnostic", async () => {
  const failed: AssistantSession = { ...session(), messages: [{ id: "failed-turn", user: "列出成都热门景点", assistant: "这次回答没有完成，请重试。",
    execution_summary: { version: 1, correlation_id: "failed-turn", answer_status: "failed" } }] };
  const fetcher = vi.fn(async (_url: RequestInfo | URL, _init?: RequestInit) => doneResponse({ ...failed, messages: [...failed.messages, { id: "new-turn", user: "列出成都热门景点", assistant: "成都景点概览" }] }));
  vi.stubGlobal("fetch", fetcher);
  setup("/assistant", { getAssistantSession: vi.fn().mockResolvedValue(failed) });
  const button = await screen.findByRole("button", { name: "重试回答" });
  await userEvent.click(button);
  await screen.findByText("成都景点概览");
  const payload = JSON.parse(fetcher.mock.calls[0][1]!.body as string);
  expect(payload.message_id).not.toBe("failed-turn");
  expect(payload.message).toBe("列出成都热门景点");
  expect(screen.getByText("这次回答没有完成，请重试。")).toBeVisible();
});

it("offers retry for a legacy provider failure without execution metadata", async () => {
  const failed: AssistantSession = { ...session(), messages: [{ id: "legacy-failure", user: "列出成都热门景点", assistant: "这次智能回答暂不可用。",
    companion_result: { response_text: "这次智能回答暂不可用。", goal_type: "travel_chat", status: "needs_information", suggestions: [], resolved_suggestion_refs: [], runtime_trace: [],
      information_gaps: [{ code: "provider_unavailable", message: "智能回答暂不可用。" }] } }] };
  setup("/assistant", { getAssistantSession: vi.fn().mockResolvedValue(failed) });
  expect(await screen.findByRole("button", { name: "重试回答" })).toBeEnabled();
});

it("offers retry for incomplete prose without retrying ordinary information gaps", async () => {
  const user = "聊聊苏州的园林、老街和小吃";
  const responseText = "苏州园林可以观察借景。\n\n这次只回答了一部分，可以重试。";
  const partial: AssistantSession = { ...session(), messages: [
    { id: "weather", user: "天气怎么样", assistant: "没有可核实的预报。",
      execution_summary: { version: 1, correlation_id: "weather", answer_status: "partial" },
      companion_result: { response_text: "没有可核实的预报。", goal_type: "travel_chat", status: "needs_information",
        suggestions: [], resolved_suggestion_refs: [], runtime_trace: [], information_gaps: [{ code: "live_fact_unavailable", message: "没有可核实的预报。" }] } },
    { id: "partial", user, assistant: responseText,
      execution_summary: { version: 1, correlation_id: "partial", answer_status: "partial" },
      companion_result: { response_text: responseText, goal_type: "travel_chat", status: "needs_information",
        suggestions: [], resolved_suggestion_refs: [], runtime_trace: [], information_gaps: [{ code: "answer_incomplete", message: "这次回答没有完整交付，可以重试。" }] } },
  ] };
  const fetcher = vi.fn(async (_url: RequestInfo | URL, _init?: RequestInit) => doneResponse({ ...partial,
    messages: [...partial.messages, { id: "new-turn", user, assistant: "园林、老街与小吃的完整介绍。" }] }));
  vi.stubGlobal("fetch", fetcher);
  setup("/assistant", { getAssistantSession: vi.fn().mockResolvedValue(partial) });

  expect(await screen.findByText("苏州园林可以观察借景。")).toBeVisible();
  expect(screen.getByText("这次只回答了一部分，可以重试。")).toBeVisible();
  const button = screen.getByRole("button", { name: "重试回答" });
  await userEvent.click(button);
  await screen.findByText("园林、老街与小吃的完整介绍。");
  const payload = JSON.parse(fetcher.mock.calls[0][1]!.body as string);
  expect(payload.message).toBe(user);
  expect(payload.message_id).not.toBe("partial");
});

it("does not project legacy or other Topic messages into C's active Topic", async () => {
  vi.stubEnv("VITE_ASSISTANT_CONTEXT_CONTRACT", "assistant-context-v1");
  const next: AssistantSession = { ...session(), messages: [
    { id: "old", user: "旧会话问题", assistant: "旧会话回答" },
    { id: "other", user: "其他话题问题", assistant: "其他话题回答", context: { version: "assistant-context-v1", topic_id: "other" } },
    { id: "current", user: "当前话题问题", assistant: "当前话题回答", context: { version: "assistant-context-v1", topic_id: "travel-main" } },
  ] };
  setup("/assistant", { getAssistantSession: vi.fn().mockResolvedValue(next) });
  expect(await screen.findByText("当前话题回答")).toBeVisible();
  expect(screen.queryByText("旧会话回答")).not.toBeInTheDocument();
  expect(screen.queryByText("其他话题回答")).not.toBeInTheDocument();
});

it("opens C's server-matched canonical place cards without inventing provider IDs", async () => {
  const next: AssistantSession = { ...session(), messages: [{ id: "c-reply", user: "推荐一个地方", assistant: "可以看看这里。", place_cards: [{
    place: { place_id: "53283e50-7288-4727-a05c-9515e8268ea2", name: "服务端匹配地点", city: "杭州市", source: "amap", retrieved_at: "2026-10-15T00:00:00Z" },
    role: "recommendation", suggestion_ids: [], detail_path: "/places/53283e50-7288-4727-a05c-9515e8268ea2", reason_kind: "assistant_advice_unverified",
  }] }] };
  setup("/elsewhere", { getAssistantSession: vi.fn().mockResolvedValue(next) });
  await userEvent.click(screen.getByText("打开助手"));
  const link = await screen.findByRole("link", { name: "服务端匹配地点 · 杭州市" });
  expect(link).toHaveAttribute("href", "/places/53283e50-7288-4727-a05c-9515e8268ea2");
  await userEvent.click(link);
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
});

it("keeps the active global session and draft when navigating and reopening the drawer", async () => {
  const { repository } = setup();
  await waitFor(() => expect(screen.getByRole("button", { name: "发送消息" })).toBeDisabled());
  await waitFor(() => expect(repository.getAssistantSession).toHaveBeenCalledWith(undefined));
  await userEvent.type(screen.getByRole("textbox", { name: "告诉助手你的旅行想法" }), "苏州适合周末吗");
  await userEvent.click(screen.getByText("切换页面"));
  await userEvent.click(screen.getByText("打开助手"));
  expect(screen.getByRole("textbox", { name: "告诉助手你的旅行想法" })).toHaveValue("苏州适合周末吗");
  expect(repository.getAssistantSession).toHaveBeenCalledTimes(1);
});

it("uses explicit Trip scope and clears it when opening from a real place", async () => {
  const { repository } = setup("/elsewhere");
  await userEvent.click(screen.getByText("聊行程"));
  await waitFor(() => expect(repository.getAssistantSession).toHaveBeenCalledWith("trip-1"));
  expect(screen.getByRole("link", { name: "查看已确认安排" })).toHaveAttribute("href", "/trips/trip-1");
  await userEvent.click(screen.getByRole("button", { name: "关闭助手" }));
  await userEvent.click(screen.getByText("聊地点"));
  await waitFor(() => expect(repository.getAssistantSession).toHaveBeenLastCalledWith(undefined));
  expect(screen.queryByText("已关联行程")).not.toBeInTheDocument();
  expect(screen.getByText("西湖区龙井路 · 浏览的地点")).toBeVisible();
  expect(screen.getByRole("link", { name: "西湖" })).toHaveAttribute("href", "/places/amap%3AB001");
});

it("streams the independent Companion endpoint with actual browse context and no Trip or physical location", async () => {
  setup("/elsewhere");
  let controller!: ReadableStreamDefaultController<Uint8Array>;
  const fetchMock = vi.fn().mockResolvedValue(new Response(new ReadableStream<Uint8Array>({ start(value) { controller = value; } }), { headers: { "Content-Type": "text/event-stream" } }));
  vi.stubGlobal("fetch", fetchMock);
  await userEvent.click(screen.getByText("聊地点"));
  const input = screen.getByRole("textbox", { name: "告诉助手你的旅行想法" });
  await waitFor(() => expect(screen.getByRole("button", { name: "发送消息" })).toBeEnabled());
  fireEvent.change(input, { target: { value: "这里适合散步吗" } });
  await userEvent.click(screen.getByRole("button", { name: "发送消息" }));
  const [url, request] = fetchMock.mock.calls[0];
  expect(url).toBe("/api/v1/assistant/sessions/global-session/messages/stream");
  expect(JSON.parse(request.body)).toEqual({ message: "这里适合散步吗", message_id: expect.any(String), read_context: { surface: "explore", place: { id: place.id, name: place.name, city: place.city, address: place.address } } });
  act(() => controller.enqueue(new TextEncoder().encode('data: {"type":"answer_delta","delta":"湖边适合慢慢走。"}\n\n')));
  expect(await screen.findByText("湖边适合慢慢走。")).toBeVisible();
  const next = { ...session(), messages: [{ id: "reply", user: "这里适合散步吗", assistant: "湖边适合慢慢走。" }] };
  act(() => controller.enqueue(new TextEncoder().encode(`data: ${JSON.stringify({ type: "done", session: next })}\n\n`)));
  await waitFor(() => expect(screen.getByRole("button", { name: "发送消息" })).toBeDisabled());
  expect(fetchMock).toHaveBeenCalledTimes(1);
});

it("keeps the conversation free of the redundant related-place form", async () => {
  const { exploreRepository } = setup("/assistant", { getAssistantSession: vi.fn().mockResolvedValue({ ...session(), messages: [{ id: "search-topic", user: "找个地方去", assistant: "可以搜索你感兴趣的地点。" }] }) });
  await screen.findByText("可以搜索你感兴趣的地点。");
  expect(screen.queryByText("查看相关地点")).toBeNull();
  expect(exploreRepository.search).not.toHaveBeenCalled();
});

it("sends the actual contextual follow-up directly", async () => {
  const next: AssistantSession = {...session(), messages:[{id:"food",user:"吃点什么",assistant:"当地小吃值得聊聊",companion_result:{response_text:"当地小吃值得聊聊",goal_type:"travel_chat",status:"completed",resolved_suggestion_refs:[],runtime_trace:[],suggestions:[{suggestion_id:"food",suggestion_type:"experience",title:"街头小吃",summary:"小吃",followup_question:"聊聊街头小吃：蛋烘糕、甜水面、冰粉",grounding:"unverified_proposal",conversation_turn_id:"food",status:"suggested"}]}}]};
  const fetcher=vi.fn(async(_url: RequestInfo|URL,_init?: RequestInit)=>doneResponse({...session(),messages:[{id:"answer",user:"追问",assistant:"小吃回答"}]}));
  vi.stubGlobal("fetch",fetcher); setup("/assistant",{getAssistantSession:vi.fn().mockResolvedValue(next)});
  await userEvent.click(await screen.findByRole("button",{name:"街头小吃"}));
  await screen.findByText("小吃回答");
  expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body)).message).toBe("聊聊街头小吃：蛋烘糕、甜水面、冰粉");
});

it("stops an unfinished response, retains partial text and restores Send", async () => {
  const stopped={...session(),messages:[{id:"stopped",user:"慢游",assistant:"已经收到的正文",status:"cancelled" as const}]};
  vi.stubGlobal("fetch",vi.fn(async(url:RequestInfo|URL,init?:RequestInit)=> {
    if(String(url).endsWith("/cancel")) return new Response(JSON.stringify({status:"cancelled"}));
    if(!String(url).endsWith("/messages/stream")) return new Response(JSON.stringify(stopped));
    const body=new ReadableStream({start(controller){controller.enqueue(new TextEncoder().encode('data: {"type":"answer_delta","delta":"已经收到的正文"}\n\n'));init?.signal?.addEventListener("abort",()=>controller.error(new DOMException("Stopped","AbortError")));}});
    return new Response(body,{headers:{"Content-Type":"text/event-stream"}});
  }));
  setup(); await userEvent.type(await screen.findByRole("textbox",{name:"告诉助手你的旅行想法"}),"慢游");
  await userEvent.click(screen.getByRole("button",{name:"发送消息"}));
  await screen.findByText("已经收到的正文");
  await userEvent.click(screen.getByRole("button",{name:"停止生成"}));
  await screen.findByText("已停止生成"); expect(screen.getByText("已经收到的正文")).toBeVisible();
  await userEvent.type(screen.getByRole("textbox",{name:"告诉助手你的旅行想法"}),"继续聊");
  expect(screen.getByRole("button",{name:"发送消息"})).toBeEnabled();
});

it('keeps Stop available after a committed pending message arrives',async()=>{
  let channel!:ReadableStreamDefaultController<Uint8Array>;let mid='';
  const stopped=()=>({...session(),messages:[{id:mid,user:'修改候选',assistant:'候选已提交，结果说明已停止。',dialogue_status:'cancelled',status:'cancelled'}]});
  vi.stubGlobal('fetch',vi.fn(async(url:RequestInfo|URL,init?:RequestInit)=>{
    if(String(url).endsWith('/cancel'))return new Response(JSON.stringify({status:'cancelled'}));
    if(!String(url).endsWith('/messages/stream'))return new Response(JSON.stringify(stopped()));
    mid=JSON.parse(String(init?.body)).message_id;
    return new Response(new ReadableStream({start(c){channel=c;init?.signal?.addEventListener('abort',()=>c.error(new DOMException('Stopped','AbortError')));}}),{headers:{'Content-Type':'text/event-stream'}});
  }));
  setup();
  fireEvent.change(await screen.findByRole('textbox',{name:'告诉助手你的旅行想法'}),{target:{value:'修改候选'}});
  fireEvent.click(screen.getByRole('button',{name:'发送消息'}));
  await waitFor(()=>expect(channel).toBeDefined());
  await act(async()=>channel.enqueue(new TextEncoder().encode(`data: ${JSON.stringify({type:'session_update',phase:'candidate',session:{...session(),messages:[{id:mid,user:'修改候选',assistant:'pending receipt',dialogue_status:'pending'}]}})}\n\n`)));
  expect(screen.queryByText('pending receipt')).toBeNull();
  await userEvent.click(screen.getByRole('button',{name:'停止生成'}));
  await screen.findByText('候选已提交，结果说明已停止。');
  expect(screen.getByText('已停止生成')).toBeVisible();
  expect(screen.queryByRole('button',{name:'停止生成'})).toBeNull();
});

it("edits a past question into a new branch and automatically sends it", async()=>{
  vi.stubEnv("VITE_DISCOVERY_PRODUCT","true"); vi.stubEnv("VITE_ASSISTANT_CONTEXT_CONTRACT","assistant-context-v1");
  localStorage.setItem("roamsync.discovery.topic","old-topic");
  const old={...session(),messages:[{id:"original",user:"去成都",assistant:"旧回答",context:{version:"assistant-context-v1" as const,topic_id:"old-topic"}}]};
  const branch={...session(),id:"branch",conversation:{topic_id:"branch-topic",parent:{session_id:old.id,message_id:"original",title:"去成都"}}};
  const fetcher=vi.fn(async(url:RequestInfo|URL,init?:RequestInit)=>{
    if(String(url).endsWith("/fork")) return new Response(JSON.stringify({session:branch,topic_id:"branch-topic"}));
    if(String(url).endsWith("/messages/stream")) return doneResponse({...branch,messages:[{id:"edited",user:"去泉州",assistant:"泉州新回答",context:{version:"assistant-context-v1",topic_id:"branch-topic"}}]});
    return new Response(JSON.stringify(old));
  });vi.stubGlobal("fetch",fetcher);setup();
  await userEvent.click(await screen.findByRole("button",{name:"编辑此提问"}));
  await userEvent.clear(screen.getByRole("textbox",{name:"编辑提问"}));await userEvent.type(screen.getByRole("textbox",{name:"编辑提问"}),"去泉州");
  await userEvent.click(screen.getByRole("button",{name:"重新发送"}));await screen.findByText("泉州新回答");
  const call=fetcher.mock.calls.find(([url])=>String(url).endsWith("/messages/stream"))!;
  expect(String(call[0])).toContain("/branch/");expect(JSON.parse(String(call[1]?.body)).context.topic_id).toBe("branch-topic");
  expect(old.messages[0].assistant).toBe("旧回答");expect(screen.getByRole("button",{name:"返回原对话"})).toBeVisible();
});

it("keeps exploration and favorites available after a model error and retries with the same message id", async () => {
  setup();
  const fetchMock = vi.fn().mockRejectedValueOnce(new Error("AI 服务暂不可用")).mockResolvedValueOnce(doneResponse({ ...session(), messages: [{ id: "m", user: "去哪里玩", assistant: "可以先比较喜欢的城市。" }] }));
  vi.stubGlobal("fetch", fetchMock);
  const input = screen.getByRole("textbox", { name: "告诉助手你的旅行想法" });
  await waitFor(() => expect(input).toBeEnabled());
  await userEvent.type(input, "去哪里玩");
  await waitFor(() => expect(screen.getByRole("button", { name: "发送消息" })).toBeEnabled());
  await userEvent.click(screen.getByRole("button", { name: "发送消息" }));
  expect(await screen.findByText("AI 服务暂不可用")).toBeVisible();
  expect(screen.getByRole("link", { name: "继续探索" })).toHaveAttribute("href", "/explore");
  expect(screen.getByRole("link", { name: "我的收藏" })).toHaveAttribute("href", "/favorites");
  expect(input).toHaveValue("去哪里玩");
  await userEvent.click(screen.getByRole("button", { name: "发送消息" }));
  expect(await screen.findByText("可以先比较喜欢的城市。")).toBeVisible();
  expect(JSON.parse(fetchMock.mock.calls[0][1].body).message_id).toBe(JSON.parse(fetchMock.mock.calls[1][1].body).message_id);
});

it.each(["walk", "transit", "driving"] as const)("renders a grounded %s route and carries canonical endpoints to the map", async mode => {
  vi.stubEnv("VITE_ASSISTANT_CONTEXT_CONTRACT", "assistant-context-v1");
  const next: AssistantSession = { ...session(), messages: [{ id: "route-reply", user: "查询步行路线", assistant: "路线结果如下。",
    context: { version: "assistant-context-v1", topic_id: "travel-main", route_request: { origin_place_id: "7489846f-f1da-596d-97f9-1a4c0a30164d", destination_place_id: "b0f84042-d619-5de6-999a-fb6e7541fa7e", mode } },
    read_tools: { route: { status: "available", result: { mode, distance_meters: 1234, duration_seconds: 900 } } },
  }] };
  setup("/assistant", { getAssistantSession: vi.fn().mockResolvedValue(next) });
  expect(await screen.findByText("1.2 公里 · 预计 15 分钟")).toBeVisible();
  expect(screen.getByRole("link", { name: "打开路线地图" })).toHaveAttribute("href", `/places/b0f84042-d619-5de6-999a-fb6e7541fa7e/route?origin_place_id=7489846f-f1da-596d-97f9-1a4c0a30164d&mode=${mode}`);
  expect(screen.getByText(new RegExp(`高德\\s*${{walk:"步行",transit:"公交",driving:"驾车"}[mode]}\\s*路线`))).toBeVisible();
});

it("shows unavailable AI routes without inventing an estimated result", async () => {
  const next: AssistantSession = { ...session(), messages: [{ id: "route-failure", user: "查询路线", assistant: "请稍后再试。", read_tools: { route: { status: "unavailable" } } }] };
  setup("/assistant", { getAssistantSession: vi.fn().mockResolvedValue(next) });
  expect(await screen.findByText("路线暂不可用，请稍后重试或在地点详情中查询路线。")).toBeVisible();
  expect(screen.queryByRole("link", { name: "打开路线地图" })).not.toBeInTheDocument();
});

it("sends the explicitly selected favorite once after session readiness, without adopting anything", async () => {
  vi.stubEnv("VITE_ASSISTANT_CONTEXT_CONTRACT", "assistant-context-v1");
  let resolveSession!:(value:AssistantSession)=>void;
  const repository={getAssistantSession:vi.fn(()=>new Promise<AssistantSession>(resolve=>{resolveSession=resolve}))};
  const fetcher=vi.fn(async(_url:RequestInfo|URL,_init?:RequestInit)=>doneResponse(session()));
  vi.stubGlobal("fetch",fetcher);
  setup("/elsewhere",repository);
  fireEvent.click(screen.getByRole("button",{name:"筹划选中收藏"}));
  await waitFor(()=>expect(repository.getAssistantSession).toHaveBeenCalledOnce());
  expect(fetcher).not.toHaveBeenCalled();
  await act(async()=>resolveSession(session()));
  await waitFor(()=>expect(fetcher).toHaveBeenCalledOnce());
  const request=JSON.parse(String(fetcher.mock.calls[0][1]?.body));
  expect(request.context.discussing_place_ids).toEqual(["00000000-0000-0000-0000-000000000001"]);
  expect(request.context.action_target).toBeNull();
  expect(request.context).not.toHaveProperty("sendImmediately");
  expect(request.context).not.toHaveProperty("preview_action_id");
  expect(fetcher.mock.calls[0][0]).toBe('/api/v1/assistant/sessions/global-session/messages/stream');
  fireEvent.click(screen.getByRole("button",{name:"关闭助手"}));
  fireEvent.click(screen.getByRole("button",{name:"打开助手"}));
  await waitFor(()=>expect(screen.getByRole("textbox",{name:"告诉助手你的旅行想法"})).toHaveValue(''));
  expect(fetcher).toHaveBeenCalledOnce();
});
it("keeps desktop page controls operable beside a non-modal assistant", async () => {
  vi.stubGlobal("innerWidth",1280);
  setup("/elsewhere");
  await act(async()=>{fireEvent.click(screen.getByRole("button",{name:"打开助手"}));});
  expect(screen.getByRole("dialog")).not.toHaveAttribute("aria-modal");
  expect(screen.queryByRole("button",{name:"关闭 AI 旅行助手"})).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("link",{name:"切换页面"}));
  expect(screen.getByText("另一个页面")).toBeInTheDocument();
  expect(document.body.style.overflow).not.toBe("hidden");
});
it("provides a narrow-screen return action and restores page scrolling without losing the draft", async () => {
  vi.stubGlobal("innerWidth",390);
  setup("/elsewhere");
  await act(async()=>{fireEvent.click(screen.getByRole("button",{name:"打开助手"}));});
  expect(screen.getByRole("dialog")).toHaveAttribute("aria-modal","true");
  expect(screen.getByText("返回浏览")).toBeInTheDocument();
  expect(document.body.style.overflow).toBe("hidden");
  fireEvent.change(screen.getByRole("textbox",{name:"告诉助手你的旅行想法"}),{target:{value:"保留这段提问"}});
  fireEvent.click(screen.getByRole("button",{name:"关闭助手"}));
  expect(document.body.style.overflow).not.toBe("hidden");
  await act(async()=>{fireEvent.click(screen.getByRole("button",{name:"打开助手"}));});
  expect(screen.getByRole("textbox",{name:"告诉助手你的旅行想法"})).toHaveValue("保留这段提问");
});

it("opens history in the conversation scroll area and returns to the current messages", async () => {
  vi.stubEnv("VITE_DISCOVERY_PRODUCT","true");
  vi.stubGlobal("fetch",vi.fn(async(url:RequestInfo|URL)=>new Response(JSON.stringify(String(url).includes('?')?{items:[],has_more:false}:session()),{headers:{"Content-Type":"application/json"}})));
  setup();
  await waitFor(()=>expect(screen.getByRole("button",{name:"历史对话"})).toBeEnabled());
  await act(async()=>{fireEvent.click(screen.getByRole("button",{name:"历史对话"}));});
  const back=screen.getByRole("button",{name:"返回当前对话"});
  expect(back.closest('.travel-assistant-messages')).not.toBeNull();
  expect(screen.queryByRole("heading",{name:/想去哪儿玩/})).not.toBeInTheDocument();
  fireEvent.click(back);
  expect(screen.getByRole("heading",{name:/想去哪儿玩/})).toBeInTheDocument();
});
