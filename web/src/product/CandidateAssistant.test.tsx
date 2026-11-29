import {fireEvent, render, screen, waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {AssistantPage,TravelAssistantProvider} from './TravelAssistant';
import type {AssistantSession,CandidatePresentation} from '../domain/types';
const candidate:CandidatePresentation={protocol_version:2,draft_id:'d',draft_version:3,prepared_id:'p',prepared_hash:'prepared-binding',presentation_hash:'presentation-binding',stage:'ready',title:'南京一日',city:'南京',start_date:'2026-11-01',end_date:'2026-11-01',summary:'上午游湖，午间留白。',stops:[{ref:'lake',name:'玄武湖',address:'玄武巷1号',day_date:'2026-11-01',start_time:'09:00',end_time:'11:00',duration_minutes:120,note:'按你的要求停留两小时',place_ref:{place_id:'lake',external_ref:{provider:'amap',provider_place_id:'B1'}},images:[]}],windows:[],routes:[],warnings:[],blockers:[],change_summary:[],trip_id:null,operation_id:null};
const session={id:'s',trip_id:null,latest_run_id:null,messages:[],pending_action:{id:'legacy',title:'南京',summary:'只记录日期',start_date:'2026-11-01',end_date:'2026-11-01',choices:[]}};
const response=(body:unknown,status=200)=>new Response(JSON.stringify(body),{status});
const mount=()=>{
  // Saving switches to the persisted Trip and reads its arrangement. Session
  // fixtures must not masquerade as that endpoint's unrelated response type.
  const sessionFetch=globalThis.fetch;
  vi.stubGlobal('fetch',(input:RequestInfo|URL,init?:RequestInit)=>
    typeof input==='string' && input.endsWith('/arrangement-items')
      ? Promise.resolve(response({version:1,trip:{id:'trip',title:'南京一日',destination:'南京',
          start_date:'2026-11-01',end_date:'2026-11-01',version:1},days:[],items:[]}))
      : sessionFetch(input,init));
  return render(<MemoryRouter initialEntries={['/']}><TravelAssistantProvider><AssistantPage/></TravelAssistantProvider></MemoryRouter>);
};
beforeEach(()=>{sessionStorage.clear();localStorage.clear();vi.stubEnv('VITE_DISCOVERY_PRODUCT','true')});
afterEach(()=>{vi.unstubAllEnvs();vi.unstubAllGlobals()});
it('recovers a conflicted candidate and binds only an explicit resend to the new version',async()=>{
 vi.stubEnv('VITE_ASSISTANT_CONTEXT_CONTRACT','assistant-context-v1');
 const topic='recovery-topic';localStorage.setItem('roamsync.discovery.topic',topic);
 const question='第二天增加一处';
 const failed={...session,pending_action:null,candidate,messages:[{id:'conflict',user:question,assistant:'页面候选已变化',
   context:{version:'assistant-context-v1',topic_id:topic},
   execution_summary:{version:1,correlation_id:'conflict',answer_status:'failed'},
   read_tools:{write_result:{status:'not_applied',reason:'candidate_binding_changed'}}}]};
 const newer={...failed,candidate:{...candidate,draft_version:4,prepared_id:'new-prepared',presentation_hash:'new-hash'}};
 const requests:Array<{url:string;body:Record<string,unknown>}>=[];
 let reads=0;
 vi.stubGlobal('fetch',vi.fn(async(url:string,init?:RequestInit)=>{
   requests.push({url,body:JSON.parse(String(init?.body??'{}'))});
   if(url.endsWith('/messages/stream'))return new Response(`data: ${JSON.stringify({type:'done',session:newer})}\n\n`,{headers:{'Content-Type':'text/event-stream'}});
   return response(++reads===1?failed:newer);
 }));
 mount();
 fireEvent.click(await screen.findByRole('button',{name:'重新读取候选'}));
 await waitFor(()=>expect(reads).toBe(2));
 expect(requests.filter(r=>r.url.endsWith('/messages/stream'))).toHaveLength(0);
 expect(screen.getByRole('textbox',{name:'告诉助手你的旅行想法'})).toHaveValue(question);
 await waitFor(()=>expect(screen.getByRole('button',{name:'发送消息'})).toBeEnabled());
 fireEvent.click(screen.getByRole('button',{name:'发送消息'}));
 await waitFor(()=>expect(requests.filter(r=>r.url.endsWith('/messages/stream'))).toHaveLength(1));
 const sent=requests.find(r=>r.url.endsWith('/messages/stream'))!.body;
 expect(sent.message).toBe(question);expect(sent.message_id).not.toBe('conflict');
 expect(sent.context).toMatchObject({displayed_candidate:{draft_version:4,prepared_id:'new-prepared',presentation_hash:'new-hash'}});
});
it('does not represent metadata as an adoptable itinerary',async()=>{vi.stubGlobal('fetch',vi.fn(async()=>response(session)));mount();expect(await screen.findByRole('button',{name:'创建旅行并生成日程'})).toBeVisible();expect(screen.queryByRole('button',{name:/采用|保存这份行程/})).toBeNull();expect(screen.getByText(/目前只有创建信息/)).toBeVisible();});
it('sends exactly the published binding and shows saving until confirmed',async()=>{let finish!:(r:Response)=>void;const writes:Array<{url:string,body:Record<string,unknown>}>=[];vi.stubGlobal('fetch',vi.fn(async(url:string,init?:RequestInit)=>{const body=JSON.parse(String(init?.body??'{}'));writes.push({url,body});if(url.endsWith('/candidate-decision'))return new Promise<Response>(resolve=>{finish=resolve});return response({...session,pending_action:null,candidate});}));mount();fireEvent.click(await screen.findByRole('button',{name:'保存这份行程'}));await waitFor(()=>expect(finish).toBeDefined());expect(screen.getByText('正在保存到我的安排')).toBeVisible();expect(screen.queryByText('已保存到我的安排')).toBeNull();const write=writes.find(r=>r.url.endsWith('/candidate-decision'))!;expect(write.url).toBe('/api/v1/assistant/sessions/s/candidate-decision');expect(write.body).toEqual({protocol_version:2,request_id:expect.any(String),prepared_id:'p',prepared_hash:'prepared-binding',presentation_hash:'presentation-binding',accept:true});finish(response({...session,pending_action:null,candidate:{...candidate,stage:'saved',trip_id:'trip'},trip_id:'trip'}));await screen.findByRole('link',{name:'查看我的安排'});expect(writes.some(r=>r.url.endsWith('/decision'))).toBe(false);});
it('preserves a specific conflict message and never claims a failed save succeeded',async()=>{vi.stubGlobal('fetch',vi.fn(async(url:string)=>url.endsWith('/candidate-decision')?response({detail:{code:'candidate_expired',message:'候选已过期，请重新核对地点和路线。'}},409):response({...session,pending_action:null,candidate})));mount();fireEvent.click(await screen.findByRole('button',{name:'保存这份行程'}));expect(await screen.findByText(/候选已过期，请重新核对地点和路线/)).toBeVisible();expect(screen.queryByText('已保存到我的安排')).toBeNull();expect(screen.queryByText(/安排刚刚有了新修改/)).toBeNull();});
it('uses candidate projection once and suppresses the legacy metadata card',async()=>{vi.stubGlobal('fetch',vi.fn(async()=>response({...session,candidate})));mount();await screen.findByRole('button',{name:'保存这份行程'});expect(screen.queryByText('只记录日期')).toBeNull();fireEvent.click(screen.getByRole('button',{name:'继续调整'}));await waitFor(()=>expect(screen.getByRole('textbox')).toHaveFocus());expect(screen.getByText('玄武湖')).toBeVisible();});

it.each(['lookup', 'direct'])('leaves an existing itinerary folded during a %s reply', async intent => {
  const recommendation = '想看展，可以看看南京博物院。';
  const message = {
    id: 'discover', user: '南京还有哪里适合看展？', assistant: recommendation,
    goal_routing: { target_runtime: 'companion' },
    execution_summary: { selection: { intent } },
  };
  vi.stubGlobal('fetch', vi.fn(async () => response({...session, pending_action: null, candidate, messages: [message]})));
  mount();
  expect(await screen.findByText(recommendation)).toBeVisible();
  const existing = screen.getByText('查看已有行程');
  expect(existing.closest('details')).not.toHaveAttribute('open');
  expect(screen.queryByRole('button', {name: '保存这份行程'})).toBeNull();
  expect(screen.queryByRole('button', {name: '继续调整'})).toBeNull();
  fireEvent.click(existing);
  expect(await screen.findByRole('button', {name: '保存这份行程'})).toBeVisible();
});

it("maps the latest recommendation beside an older itinerary and lets earlier cards choose their own points", async () => {
  type PlaceCard = NonNullable<AssistantSession["messages"][number]["place_cards"]>[number];
  const lakeId = "11111111-1111-4111-8111-111111111111";
  const museumId = "11111111-1111-4111-8111-222222222222";
  const placeCard = (id: string, name: string, providerId: string, longitude: number): PlaceCard => ({
    place: {
      place_id: id, name, city: "南京", external_ref: { provider: "amap", provider_place_id: providerId },
      source: "amap", retrieved_at: "2026-11-17", longitude, latitude: 32.07, coordinate_system: "gcj02",
    },
    role: "discussed", detail_path: `/places/${id}`, reason_kind: "retrieved_reference", suggestion_ids: [],
  });
  const current = {
    ...session, pending_action: null,
    candidate: {
      ...candidate, stops: [{ ...candidate.stops[0],
        place_ref: { place_id: lakeId, external_ref: { provider: "amap", provider_place_id: "B1" } },
      }],
    },
    messages: [
      { id: "original", user: "安排玄武湖", assistant: "安排玄武湖。", place_cards: [placeCard(lakeId, "玄武湖", "B1", 118.79)] },
      { id: "consultation", user: "还想比较室内馆", assistant: "可以看南京博物院。",
        goal_routing: { target_runtime: "companion" }, place_cards: [placeCard(museumId, "南京博物院", "B2", 118.83)] },
    ],
  };
  vi.stubGlobal("fetch", vi.fn(async () => response(current)));
  mount();

  const switcher = await screen.findByRole("combobox", { name: "地图地点" });
  expect(switcher).toHaveValue(museumId);
  expect(screen.getByRole("button", { name: "在地图上定位南京博物院" })).toHaveTextContent("南京博物院");
  fireEvent.click(screen.getByRole("button", { name: "在地图上定位玄武湖" }));
  expect(switcher).toHaveValue(lakeId);
  expect(screen.queryByText("点击定位地图", { exact: true })).not.toBeInTheDocument();
});

it("opens only the map and renders safe itinerary review and confirmation in the conversation", async () => {
  let current: AssistantSession = { ...session, pending_action: null };
  let writes = 0;
  const id = "11111111-1111-4111-8111-111111111111";
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (!url.endsWith("/messages/stream")) return response(current);
    const request = JSON.parse(String(init?.body));
    writes += 1;
    const turn: AssistantSession["messages"][number] = {
      id: request.message_id, user: request.message,
      assistant: writes === 1 ? "玄武湖适合散步。" : "已准备需要核对的行程。",
    };
    if (writes > 1) turn.presentation = {
      version: 1, text_sha256: "receipt", text_blocks: [{ id: "receipt", markdown: turn.assistant }],
      inserts: [], resources: {},
    };
    if (writes === 1) {
      turn.place_cards = [{
        place: { place_id: id, name: "玄武湖", city: "南京", source: "amap", retrieved_at: "2026-11-17",
          longitude: 118.79, latitude: 32.07, coordinate_system: "gcj02" },
        role: "discussed", suggestion_ids: [], detail_path: `/places/${id}`, reason_kind: "retrieved_reference",
      }];
      turn.presentation = {
        version: 1, text_sha256: "lake", text_blocks: [{ id: "lake", markdown: turn.assistant }],
        inserts: [{ after: "lake", type: "map", ref: "nearby-map" }],
        resources: { "nearby-map": { cards: turn.place_cards, semantics: "positions_only" } },
      };
    }
    current = {
      ...current, messages: [...current.messages, turn],
      candidate: writes > 1 ? { ...candidate, windows: [{ ref: "meal", kind: "meal", label: "午休",
        day_date: "2026-11-01", start_time: "12:00", end_time: "13:00" }] } : null,
    };
    return new Response(`data: ${JSON.stringify({ type: "done", session: current })}\n\n`, {
      headers: { "Content-Type": "text/event-stream" },
    });
  }));
  mount();
  const composer = screen.getByRole("textbox", { name: "告诉助手你的旅行想法" });
  const send = async (text: string) => {
    fireEvent.change(composer, { target: { value: text } });
    const button = screen.getByRole("button", { name: "发送消息" });
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);
  };
  expect(screen.queryByRole("region", { name: "对话地图" })).toBeNull();
  await send("南京适合散步的地方？");
  expect(await screen.findByRole("combobox", { name: "地图地点" })).toHaveValue(id);
  expect(screen.queryByRole("region", { name: "回答中的地点" })).toBeNull();
  expect(screen.getAllByRole("button", { name: "在地图上定位玄武湖" })).toHaveLength(1);
  expect(screen.queryByRole("complementary", { name: "行程" })).toBeNull();
  await send("请排成一日行程。");
  expect(await screen.findByRole("button", { name: "保存这份行程" })).toBeVisible();
  const plan = screen.getByRole("group", { name: "当前行程与确认" });
  expect(plan.closest(".assistant-answer-content")).not.toBeNull();
  expect(plan).toHaveTextContent("玄武湖（09:00—11:00）");
  expect(plan).toHaveTextContent("午休（12:00—13:00）");
  expect(screen.queryByRole("button", { name: "查看完整行程" })).toBeNull();
  expect(screen.queryByRole("complementary", { name: "行程" })).toBeNull();
  fireEvent.change(composer, { target: { value: "午后想多留些时间。" } });
  fireEvent.click(screen.getByRole("button", { name: "关闭对话地图" }));
  expect(screen.queryByRole("region", { name: "对话地图" })).toBeNull();
  expect(screen.getByRole("button", { name: "保存这份行程" })).toBeVisible();
  expect(composer).toHaveValue("午后想多留些时间。");
  expect(screen.queryByText("已准备需要核对的行程。")).toBeNull();
  expect(writes).toBe(2);
});

it.each([
  ["已准备一份行程预览，请核对后保存。玄武湖需提前预约。", candidate.stops],
  ["已准备一份行程预览，请核对后保存。", []],
])("preserves the original reply when it carries additional text or there are no itinerary rows", async (reply, stops) => {
  vi.stubGlobal("fetch", vi.fn(async () => response({
    ...session, pending_action: null, candidate: { ...candidate, stops },
    messages: [{ id: "reply", user: "安排南京一日游", assistant: reply }],
  })));
  mount();
  expect(await screen.findByText(reply)).toBeVisible();
});

it('reuses the same exact request identity after an uncertain network failure',async()=>{
  const requests:Array<Record<string,unknown>>=[];
  vi.stubGlobal('fetch',vi.fn(async(url:string,init?:RequestInit)=>{
    if(url.endsWith('/candidate-decision')){
      requests.push(JSON.parse(String(init?.body)));
      if(requests.length===1)throw new Error('连接中断，请重试');
      return response({...session,pending_action:null,candidate:{...candidate,stage:'saved',trip_id:'trip'},trip_id:'trip'});
    }
    return response({...session,pending_action:null,candidate});
  }));
  mount();fireEvent.click(await screen.findByRole('button',{name:'保存这份行程'}));
  await screen.findByText(/连接中断，请重试/);
  fireEvent.click(screen.getByRole('button',{name:'保存这份行程'}));
  await screen.findByRole('link',{name:'查看我的安排'});
  expect(requests).toHaveLength(2);
  expect(requests[1]).toEqual(requests[0]);
});

it('rereads the same session on explicit recovery and enables only its new binding',async()=>{
  let reads=0;
  vi.stubGlobal('fetch',vi.fn(async(url:string)=>{
    if(url.endsWith('/candidate-decision'))return response({detail:{code:'candidate_expired',message:'候选已过期'}},409);
    reads++;
    return response({...session,pending_action:null,candidate:reads<3?candidate:{...candidate,prepared_id:'p-new',presentation_hash:'new'}});
  }));
  mount();fireEvent.click(await screen.findByRole('button',{name:'保存这份行程'}));
  await screen.findByText(/保存未完成：候选已过期/);
  await waitFor(()=>expect(reads).toBe(2));
  expect(screen.getByRole('button',{name:'保存这份行程'})).toBeDisabled();
  fireEvent.click(screen.getByRole('button',{name:'重新读取当前状态'}));
  expect(await screen.findByRole('button',{name:'保存这份行程'})).toBeEnabled();
  expect(reads).toBe(3);
});
it.each([[true, true], [false, true], [true, false]])('binds the selected identity only on the latest question (current=%s, duplicate=%s)',async(current, duplicate)=>{
 vi.stubEnv('VITE_ASSISTANT_CONTEXT_CONTRACT','assistant-context-v1');
 localStorage.setItem('roamsync.discovery.topic','choice-topic');
 const question='第二天增加一个景点。选择连岛景区（连岛街道）';
 const writes:Array<Record<string,unknown>>=[];
 const choice={...session,pending_action:null,candidate,messages:[{id:'choice',user:'第二天增加一个景点',assistant:'请选择地点',tool:'reply',run_id:null,place_cards:[{place:{place_id:'11111111-1111-4111-8111-111111111111',name:'连岛景区',city:'连云港',address:'连岛街道',source:'amap',retrieved_at:'2026-10-28T00:00:00Z'},role:'discussed',suggestion_ids:[],detail_path:'/places/11111111-1111-4111-8111-111111111111',reason_kind:'assistant_advice_unverified',selection_question:question}]}]};
 vi.stubGlobal('fetch',vi.fn(async(url:string,init?:RequestInit)=>{if(init?.body)writes.push(JSON.parse(String(init.body)));return response(choice)}));
 Object.assign(choice.messages[0],{context:{version:'assistant-context-v1',topic_id:'choice-topic'}});
 const first = choice.messages[0].place_cards[0];
 const second = {...first,place:{...first.place,place_id:'22222222-2222-4222-8222-222222222222'}};
 if (duplicate) choice.messages[0].place_cards.push(second);
 if (!current) choice.messages.push({...choice.messages[0],id:'later',assistant:'另一个回答',place_cards:[]});
 mount();
 const firstChoice = await screen.findByRole('button',{name:duplicate ? '选择第1项 连岛景区 · 连岛街道' : '选择连岛景区 · 连岛街道'});
 const chosen = duplicate ? screen.getByRole('button',{name:'选择第2项 连岛景区 · 连岛街道'}) : firstChoice;
 if (duplicate) {
   expect(screen.getByRole('link',{name:'查看第1项地图'})).toHaveAttribute('href',`/places/${first.place.place_id}/map`);
   expect(screen.getByRole('link',{name:'查看第2项地图'})).toHaveAttribute('href',`/places/${second.place.place_id}/map`);
 }
 if (!current) {
   expect(firstChoice).toBeDisabled();
   expect(chosen).toBeDisabled();
   expect(writes.some(body=>body.message===question)).toBe(false);
   return;
 }
 fireEvent.click(chosen);
 await waitFor(()=>expect(writes.some(body=>body.message===question)).toBe(true));
 expect(writes.find(body=>body.message===question)?.context).toMatchObject({place_choice:{question_message_id:'choice',place_id:(duplicate ? second : first).place.place_id}});
});

it('binds a chat message to the candidate currently displayed',async()=>{
 vi.stubEnv('VITE_ASSISTANT_CONTEXT_CONTRACT','assistant-context-v1');
 const writes:Array<Record<string,unknown>>=[];
 vi.stubGlobal('fetch',vi.fn(async(_url:string,init?:RequestInit)=>{
   if(init?.body)writes.push(JSON.parse(String(init.body)));
   return response({...session,pending_action:null,candidate});
 }));
 mount();
 await screen.findByRole('button',{name:'保存这份行程'});
 fireEvent.change(screen.getByRole('textbox',{name:'告诉助手你的旅行想法'}),{target:{value:'第二天增加一处'}});
 fireEvent.click(screen.getByRole('button',{name:'发送消息'}));
 await waitFor(()=>expect(writes.some(body=>body.message==='第二天增加一处')).toBe(true));
 expect(writes.find(body=>body.message==='第二天增加一处')?.context).toMatchObject({displayed_candidate:{
   draft_id:candidate.draft_id,draft_version:candidate.draft_version,
   prepared_id:candidate.prepared_id,prepared_hash:candidate.prepared_hash,
   presentation_hash:candidate.presentation_hash,
 }});
});
