import {cleanup,render,screen} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {afterEach,expect,it,vi} from 'vitest';
import {AssistantDecisions} from './AssistantDecisions';

const state=vi.hoisted(()=>({run:{id:'failed',status:'failed',error_code:'planner_unavailable',error_message:'planner provider could not be reached'}}));
vi.mock('./TravelAssistant',()=>({useTravelAssistant:()=>state}));
afterEach(cleanup);
it('shows a useful Chinese failure on the active assistant and keeps diagnostic data intact',()=>{
  render(<MemoryRouter><AssistantDecisions/></MemoryRouter>);
  expect(screen.getByRole('alert')).toHaveTextContent('暂时连不上 AI 服务');
  expect(screen.getByRole('alert')).not.toHaveTextContent('planner provider');
  expect(state.run.error_message).toBe('planner provider could not be reached');
});
