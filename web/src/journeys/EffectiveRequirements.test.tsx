import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {RequirementList,type RequirementsState} from './EffectiveRequirements';

const first={id:'first',key:'user_requirement',text:'下午何园',value:null,strength:'soft' as const,
  status:'active' as const,scope:{kind:'draft',draft_id:'draft-test',city:'扬州'}};
const latest={...first,id:'latest'};
afterEach(()=>{cleanup();vi.unstubAllGlobals()});

it('shows one exact duplicate and revokes the latest source identity',async()=>{
  const fetcher=vi.fn(async(_url:RequestInfo|URL,_init?:RequestInit)=>new Response('{}',{status:200}));vi.stubGlobal('fetch',fetcher);
  const reload=vi.fn();
  const state:RequirementsState={version:3,records:[first,latest],effective_by_day:{'1':[latest]}};
  render(<RequirementList kind="draft" id="draft-test" state={state} error={undefined} reload={reload}/>);
  expect(screen.getAllByRole('button',{name:'编辑偏好：下午何园'})).toHaveLength(1);
  fireEvent.click(screen.getByRole('button',{name:'编辑偏好：下午何园'}));
  fireEvent.click(screen.getByRole('button',{name:'取消这条偏好'}));
  await waitFor(()=>expect(reload).toHaveBeenCalledOnce());
  expect(JSON.parse(fetcher.mock.calls[0][1]?.body as string).requirement_id).toBe('latest');
});

it('keeps different scopes and strengths separately editable',()=>{
  const scoped={...first,id:'day-two',scope:{...first.scope,kind:'day',day_index:2}};
  const hard={...first,id:'hard',strength:'hard' as const};
  const state:RequirementsState={version:1,records:[first,scoped,hard],effective_by_day:{'1':[first,hard],'2':[scoped,hard]}};
  render(<RequirementList kind="draft" id="draft-test" state={state} error={undefined} reload={vi.fn()}/>);
  expect(screen.getAllByRole('button',{name:'编辑偏好：下午何园'})).toHaveLength(3);
});
