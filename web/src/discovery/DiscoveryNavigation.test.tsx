import {act,cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {MemoryRouter,useLocation,useNavigate} from 'react-router-dom';
import * as AssistantModule from '../product/TravelAssistant';
import type {ExplorePlace} from '../domain/explore';
import {DiscoveryApp} from './DiscoveryApp';
import {PlaceContentRepository} from '../data/placeContentRepository';
const json=(body:unknown)=>new Response(JSON.stringify(body));
function Location(){const l=useLocation();return <output data-testid="url">{l.pathname+l.search}</output>}

// Bound DOM lookup before checking its accessible role/name. A global role scan
// of this real route tree evaluates visibility through all imported CSS rules.
function namedButton(name:string){const element=screen.getByText(name,{selector:'button'});expect(element).toHaveRole('button');expect(element).toHaveAccessibleName(name);return element}
function namedControl(name:string,role='textbox'){const element=screen.getByLabelText(name);expect(element).toHaveRole(role);expect(element).toHaveAccessibleName(name);return element}
function namedLink(name:string){const element=screen.getByText(name,{selector:'a'});expect(element).toHaveRole('link');expect(element).toHaveAccessibleName(name);return element}
function heading(name:string){const element=screen.getByText(name,{selector:'h1,h2,h3,h4'});expect(element).toHaveRole('heading');expect(element).toHaveAccessibleName(name);return element}
async function findHeading(name:string){await screen.findByText(name,{selector:'h1,h2,h3,h4'});return heading(name)}
beforeEach(()=>{sessionStorage.clear();localStorage.clear();vi.stubGlobal('scrollTo',vi.fn());vi.spyOn(PlaceContentRepository.prototype,'discover').mockResolvedValue({items:[],source:'高德',fetched_at:''});vi.spyOn(PlaceContentRepository.prototype,'favorites').mockResolvedValue({items:[],source:'高德',fetched_at:''});vi.stubGlobal('fetch',vi.fn(async(url:string)=>json(url.includes('/locations/cities')?[{name:'成都市'}]:{})))});
afterEach(()=>{cleanup();vi.restoreAllMocks();vi.unstubAllGlobals()});
it('keeps successful search in Explore and restores its URL on a fresh mount',async()=>{
 const mounted=render(<MemoryRouter initialEntries={['/explore/search']}><DiscoveryApp/><Location/></MemoryRouter>);
 // Role queries across the full styled route tree repeatedly compute visibility
 // for every SVG/button. Keep the same controls and assertions, but bound lookup.
 const input=screen.getByLabelText('城市或地点'),region=screen.getByLabelText('所在城市');
 expect(input).toHaveRole('textbox');expect(input).toHaveAccessibleName('城市或地点');expect(region).toHaveRole('textbox');expect(region).toHaveAccessibleName('所在城市');
 fireEvent.change(input,{target:{value:'人民公园'}});fireEvent.change(region,{target:{value:'成都'}});
 const search=screen.getByText('搜索',{selector:'button'});expect(search).toHaveRole('button');expect(search).toHaveAccessibleName('搜索');
 await waitFor(()=>expect(search).toBeEnabled());fireEvent.click(search);
 await waitFor(()=>expect(screen.getByTestId('url').textContent).toMatch(/^\/explore\?city=/));const url=screen.getByTestId('url').textContent!;
 expect(screen.queryByLabelText('告诉助手你的旅行想法')).not.toBeInTheDocument();mounted.unmount();sessionStorage.clear();
 render(<MemoryRouter initialEntries={[url]}><DiscoveryApp/></MemoryRouter>);
 await waitFor(()=>expect(PlaceContentRepository.prototype.discover).toHaveBeenCalledWith(expect.objectContaining({city:'成都市',q:'人民公园'}),expect.objectContaining({use_preferences:true}),expect.any(AbortSignal)));
});
it('takes favorites back to Explore via its empty state and shared navigation',async()=>{
 render(<MemoryRouter initialEntries={['/favorites']}><DiscoveryApp/></MemoryRouter>);
 await screen.findByText('去探索',{selector:'a'});expect(namedLink('去探索')).toHaveAttribute('href','/explore');expect(screen.getByLabelText('探索',{selector:'a'})).toHaveAttribute('href','/explore');
});

const place = (id:string,name:string,city='成都市'): ExplorePlace => ({id, name, city, provider:'amap', provider_place_id:id, category:'food',address:'测试地址',location:{longitude:104.06,latitude:30.67,coordinate_system:'gcj02'},rating:null,reference_cost_yuan:null,price_status:'unknown',photos:[],source_url:'https://example.test',retrieved_at:'2026-10-26T00:00:00Z',description:null,phone:null});
it('header assistant carries the current route receipt without trusting displayed duration',async()=>{
 const target=place('00000000-0000-0000-0000-000000000001','宽窄巷子');
 vi.spyOn(PlaceContentRepository.prototype,'detail').mockResolvedValue(target);
 sessionStorage.setItem('roamsync.discovery.v1',JSON.stringify({routes:{[target.id]:{query:'武侯祠',originName:'武侯祠',mode:'transit',result:{reference_id:'server-owned-route',duration_seconds:2700}}}}));
 const openAssistant=vi.fn();
 vi.spyOn(AssistantModule,'useOptionalTravelAssistant').mockReturnValue({openAssistant} as unknown as NonNullable<ReturnType<typeof AssistantModule.useOptionalTravelAssistant>>);
 render(<MemoryRouter initialEntries={[`/places/${target.id}/route`]}><DiscoveryApp/></MemoryRouter>);
 await screen.findByText('怎么去',{exact:false,selector:'h1'});
 fireEvent.click(screen.getByLabelText('旅行助手',{selector:'button'}));
 await waitFor(()=>expect(openAssistant).toHaveBeenCalledWith({place:target,routeReference:'server-owned-route',returnTo:`/places/${target.id}/route`}));
 expect(openAssistant.mock.calls[0][0]).not.toHaveProperty('duration_seconds');
});
it('continues provider pages without duplicate canonical places and shows concrete reasons',async()=>{
 const one={...place('00000000-0000-0000-0000-000000000001','测试茶馆'),district:'青羊区',recommendation_reasons:['地点名称匹配你明确保存的兴趣：茶馆']};
 const two=place('00000000-0000-0000-0000-000000000002','测试公园');
 vi.mocked(PlaceContentRepository.prototype.discover).mockResolvedValueOnce({items:[one],source:'高德',fetched_at:'',page:1,has_more:true,total:30}).mockResolvedValueOnce({items:[one,two],source:'高德',fetched_at:'',page:2,has_more:false,total:30});
 render(<MemoryRouter initialEntries={['/explore?city=成都市']}><DiscoveryApp/></MemoryRouter>);
 expect(await screen.findByText('地点名称匹配你明确保存的兴趣：茶馆')).toBeInTheDocument();
 const more=screen.getByText('继续浏览',{selector:'button'});expect(more).toHaveRole('button');expect(more).toHaveAccessibleName('继续浏览');expect(more).toBeVisible();fireEvent.click(more);
 const next=await screen.findByText('测试公园',{selector:'h3'});expect(next).toHaveRole('heading');expect(next).toHaveAccessibleName('测试公园');
 const originals=screen.getAllByText('测试茶馆',{selector:'h3'});expect(originals).toHaveLength(1);expect(originals[0]).toHaveRole('heading');expect(originals[0]).toHaveAccessibleName('测试茶馆');
 expect(PlaceContentRepository.prototype.discover).toHaveBeenLastCalledWith(expect.objectContaining({page:2,city:'成都市'}),expect.objectContaining({use_preferences:true}));
 expect(screen.queryByText('继续浏览',{selector:'button'})).not.toBeInTheDocument();
});
it('filters favorites and passes only explicitly checked canonical places to the assistant',async()=>{
 const one=place('00000000-0000-0000-0000-000000000001','成都茶馆'),two=place('00000000-0000-0000-0000-000000000002','成都公园'),other=place('00000000-0000-0000-0000-000000000003','杭州茶馆','杭州市');
 vi.mocked(PlaceContentRepository.prototype.favorites).mockResolvedValue({items:[one,two,other],source:'高德',fetched_at:''});
 const openAssistant=vi.fn();
 vi.spyOn(AssistantModule,'useTravelAssistant').mockReturnValue({openAssistant} as unknown as ReturnType<typeof AssistantModule.useTravelAssistant>);
 render(<MemoryRouter initialEntries={['/favorites']}><DiscoveryApp/></MemoryRouter>);
 await screen.findByLabelText('收藏城市');const city=namedControl('收藏城市','combobox');
 fireEvent.change(city,{target:{value:'成都市'}});
 expect(screen.queryByText('杭州茶馆',{selector:'h3'})).not.toBeInTheDocument();
 fireEvent.click(namedControl('选择成都茶馆','checkbox'));
 fireEvent.click(namedButton('用选中地点筹划'));
 expect(openAssistant).toHaveBeenLastCalledWith(expect.objectContaining({places:[one],city:'成都市',sendImmediately:true}));
 fireEvent.change(namedControl('搜索收藏'),{target:{value:'无匹配'}});
 expect(namedButton('用选中地点筹划')).toBeDisabled();
 expect(heading('没有匹配的收藏')).toBeInTheDocument();
});
it('exposes real preference route from the main navigation',async()=>{
 render(<MemoryRouter initialEntries={['/preferences']}><DiscoveryApp/></MemoryRouter>);
 expect(screen.getByLabelText('偏好设置',{selector:'a'})).toHaveAttribute('href','/preferences');
 expect(await screen.findByLabelText('兴趣关键词')).toBeInTheDocument();
});

it('nearby inherits the selected place and food intent remains manually overridable',async()=>{
 const center=place('00000000-0000-0000-0000-000000000001','成都茶馆');
 render(<MemoryRouter initialEntries={[{pathname:'/nearby',state:{city:center.city,place:center}}]}><DiscoveryApp/></MemoryRouter>);
 await screen.findByLabelText("切换城市，当前成都");
 expect(namedControl("搜索中心名称")).toHaveValue("成都茶馆");
 fireEvent.change(namedControl("附近关键词"), { target: { value: "附近美食" } });
 expect(namedButton("餐饮")).toHaveAttribute("aria-pressed", "true");
 fireEvent.click(namedButton("景点"));
 fireEvent.change(namedControl("附近关键词"), { target: { value: "公园附近小吃" } });
 expect(namedButton("景点")).toHaveAttribute("aria-pressed", "true");
});

it("switches the map city only after selecting a city suggestion", async () => {
 render(<MemoryRouter initialEntries={["/explore"]}><DiscoveryApp/></MemoryRouter>);
 await waitFor(() => expect(PlaceContentRepository.prototype.discover).toHaveBeenCalledOnce());
 const field = namedControl("搜索城市（中文或拼音）", "combobox");
 const menu = () => within(screen.getByLabelText("城市候选"));
 fireEvent.change(field, { target: { value: "南" } });
 expect(menu().getByRole("option", { name: /南京/ })).toBeInTheDocument();
 expect(menu().getByRole("option", { name: /南昌/ })).toBeInTheDocument();
 expect(PlaceContentRepository.prototype.discover).toHaveBeenCalledOnce();
 fireEvent.click(menu().getByRole("option", { name: /南京/ }));
 await waitFor(() => expect(PlaceContentRepository.prototype.discover).toHaveBeenCalledTimes(2));
 expect(screen.getByLabelText("切换城市，当前南京")).toBeInTheDocument();
 for (const input of ["南昌", "NanChang", "NanChang, China", "南昌 青山湖区"]) {
  fireEvent.change(field, { target: { value: input } });
  const options = screen.getByLabelText("城市候选").querySelectorAll('[role="option"]');
  expect(options).toHaveLength(1);
  expect(options[0]).toHaveTextContent("南昌");
 }
 expect(menu().getByRole("option", { name: /南昌/ })).toBeInTheDocument();
 expect(PlaceContentRepository.prototype.discover).toHaveBeenCalledTimes(2);
 fireEvent.keyDown(field, { key: "Enter" });
 await waitFor(() => expect(PlaceContentRepository.prototype.discover).toHaveBeenLastCalledWith(
  expect.objectContaining({ city: "南昌市" }), expect.objectContaining({ center: expect.any(Object) }), expect.any(AbortSignal),
 ));
});

it('saving preferences returns to the original city and refreshes its existing result without another search click',async()=>{
 let preferences={version:'travel-preferences-v1',preferred_categories:[],interests:[] as string[]};
 vi.stubGlobal('fetch',vi.fn(async(url:string,init?:RequestInit)=>{
  if(url.includes('/travel-preferences')){if(init?.method==='PUT')preferences=JSON.parse(String(init.body));return json(preferences)}
  return json({});
 }));
 vi.mocked(PlaceContentRepository.prototype.discover).mockImplementation(async(input)=>({items:[place('00000000-0000-0000-0000-000000000001',preferences.interests.includes('博物馆')?'按新兴趣推荐的博物馆':'原来的地点',input.city)],source:'高德',fetched_at:'',page:1,has_more:false}));
 render(<MemoryRouter initialEntries={['/explore?city=成都市']}><DiscoveryApp/><Location/></MemoryRouter>);
 await waitFor(()=>expect(PlaceContentRepository.prototype.discover).toHaveBeenCalledOnce());
 await findHeading('原来的地点');
 fireEvent.click(screen.getByLabelText('偏好设置',{selector:'a'}));
 const input=await screen.findByLabelText('兴趣关键词');
 await waitFor(()=>expect(input).toBeEnabled());
 fireEvent.change(input,{target:{value:'博物馆'}});
 fireEvent.click(namedButton('保存并更新探索'));
 await waitFor(()=>expect(preferences.interests).toEqual(['博物馆']));
 await waitFor(()=>expect(PlaceContentRepository.prototype.discover).toHaveBeenCalledTimes(2));
 await findHeading('按新兴趣推荐的博物馆');
 expect(screen.queryByText('原来的地点',{selector:'h3'})).not.toBeInTheDocument();
 expect(new URL(screen.getByTestId('url').textContent!, 'http://localhost').searchParams.get('city')).toBe('成都市');
});
function CitySwitch(){const navigate=useNavigate();return <button onClick={()=>navigate('/explore?city=杭州市')}>切换杭州</button>}
it('a late old-city preference refresh cannot replace the newly selected city',async()=>{
 let resolvePreferences!:(value:Response)=>void;
 const preferencesRead=new Promise<Response>(resolve=>{resolvePreferences=resolve});
 vi.stubGlobal('fetch',vi.fn((url:string)=>url.includes('/travel-preferences')?preferencesRead:Promise.resolve(json({}))));
 let resolveOld!:(value:{items:ExplorePlace[];source:string;fetched_at:string})=>void;
 const oldRefresh=new Promise<{items:ExplorePlace[];source:string;fetched_at:string}>(resolve=>{resolveOld=resolve});
 let oldSignal:AbortSignal|undefined;
 vi.mocked(PlaceContentRepository.prototype.discover)
  .mockResolvedValueOnce({items:[place('00000000-0000-0000-0000-000000000001','成都原结果')],source:'高德',fetched_at:''})
  .mockImplementationOnce((_input,_filters,signal)=>{oldSignal=signal;return oldRefresh})
  .mockResolvedValue({items:[place('00000000-0000-0000-0000-000000000002','杭州新结果','杭州市')],source:'高德',fetched_at:''});
 render(<MemoryRouter initialEntries={['/explore?city=成都市']}><DiscoveryApp/><CitySwitch/></MemoryRouter>);
 // The city query must wait for preferences. Resolve it deliberately rather
 // than letting an expensive synchronous role query starve these microtasks.
 expect(PlaceContentRepository.prototype.discover).not.toHaveBeenCalled();
 await act(async()=>resolvePreferences(json({version:'travel-preferences-v1',preferred_categories:[],interests:[]})));
 await waitFor(()=>expect(PlaceContentRepository.prototype.discover).toHaveBeenCalledTimes(1));
 await findHeading('成都原结果');
 act(()=>window.dispatchEvent(new CustomEvent('roamsync:travel-preferences-saved',{detail:{preferences:{version:'travel-preferences-v1',preferred_categories:[],interests:['茶馆']},source:'explicit-user-selection'}})));
 await waitFor(()=>expect(PlaceContentRepository.prototype.discover).toHaveBeenCalledTimes(2));
 expect(oldSignal?.aborted).toBe(false);
 fireEvent.click(namedButton('切换杭州'));
 await findHeading('杭州新结果');
 expect(oldSignal?.aborted).toBe(true);
 expect(vi.mocked(PlaceContentRepository.prototype.discover).mock.calls.map(([input])=>input.city)).toEqual(['成都市','成都市','杭州市']);
 // The adapter intentionally ignores cancellation and resolves late: neither
 // its old result nor its completion may replace the new city's result.
 await act(async()=>resolveOld({items:[place('00000000-0000-0000-0000-000000000003','成都迟到结果')],source:'高德',fetched_at:''}));
 expect(heading('杭州新结果')).toBeInTheDocument();
 expect(screen.queryByText('成都迟到结果',{selector:'h3'})).not.toBeInTheDocument();
});
