import {expect,it} from 'vitest';
import {planningErrorMessage} from './planningMessages';

it.each([
  ['planner_unavailable','暂时连不上 AI 服务'],
  ['planner_timeout','AI 规划超时'],
  ['planning_run_timeout','AI 规划超时'],
  ['planner_rate_limited','配额暂时耗尽'],
  ['planner_authentication_failed','配置或权限有问题'],
  ['planner_permission_denied','配置或权限有问题'],
  ['planner_map_unavailable','无法核实所需路线'],
  ['planner_requested_place_unresolved','确认地点名称与城市'],
  ['planner_constraints_unsatisfied','满足时间与预算'],
  ['planner_invalid_output','完整、可核对的方案'],
  ['planning_graph_failed','暂时无法完成规划'],
])('uses %s to explain the specific failure without leaking diagnostics',(code,copy)=>{
  const result=planningErrorMessage('internal diagnostic trace',code);
  expect(result).toContain(copy);expect(result).not.toContain('internal');
});
it('uses authoritative failure code before incidental network wording',()=>{
  expect(planningErrorMessage('fetch failed','planner_authentication_failed')).toContain('配置或权限有问题');
  expect(planningErrorMessage('unknown diagnostic','constructor')).toContain('暂时无法完成规划');
});
it.each(['planner provider could not be reached','provider unavailable','Failed to fetch'])('handles legacy network diagnostics without a code: %s',message=>{
  expect(planningErrorMessage(message)).toContain('暂时连不上 AI 服务');
});
it('keeps actionable Chinese business feedback while hiding technical or unknown failures',()=>{
  expect(planningErrorMessage('第二天的固定预约与新时间冲突，请调整出发时间。')).toBe('第二天的固定预约与新时间冲突，请调整出发时间。');
  for(const raw of ['Unexpected provider secret', '地图查询失败: ValueError in planner_resolver', '服务错误 SELECT token FROM credentials',undefined]){
    const result=planningErrorMessage(raw);
    expect(result).toContain('暂时无法完成规划');expect(result).not.toMatch(/secret|ValueError|SELECT|credentials/);
  }
});
