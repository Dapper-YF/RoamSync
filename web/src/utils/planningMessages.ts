const messages = {
  network: "暂时连不上 AI 服务，请稍后重试。已保存的行程和候选方案仍然保留。",
  timeout: "AI 规划超时，可以稍后重新提出要求。已保存的行程和候选方案仍然保留。",
  quota: "AI 或地图服务配额暂时耗尽，请稍后重试。当前正式行程不会受到影响。",
  configuration: "规划服务的配置或权限有问题，暂时无法生成方案，请联系维护者处理。",
  map: "暂时无法核实所需路线，方案未保存。请稍后重试或调整出行方式。",
  place: "暂时无法核实所需地点，方案未保存。请确认地点名称与城市后再试。",
  research: "暂时无法取得所需地点资料，方案未保存。请稍后重试。",
  constraints: "暂时没有找到同时满足时间与预算等要求的方案。请调整需求后重试，原行程仍然保留。",
  output: "这次没有生成完整、可核对的方案，请重新提出要求。原行程仍然保留。",
  generic: "这次暂时无法完成规划，请稍后重新提出要求。原行程仍然保留。",
};
const codes: Record<string, string> = {
  planner_unavailable: messages.network,
  planner_timeout: messages.timeout, planning_run_timeout: messages.timeout,
  planner_rate_limited: messages.quota, planner_insufficient_balance: messages.configuration,
  planner_not_configured: messages.configuration, planner_authentication_failed: messages.configuration,
  planner_permission_denied: messages.configuration, planner_search_authentication_failed: messages.configuration,
  planner_map_unavailable: messages.map, planner_requested_place_unresolved: messages.place,
  planner_research_unavailable: messages.research,
  planner_constraints_unsatisfied: messages.constraints, goal_constraints_unsatisfied: messages.constraints,
  planner_incomplete_output: messages.output, planner_invalid_output: messages.output,
  planner_research_incomplete_output: messages.output, planner_research_invalid_output: messages.output,
  planner_request_rejected: messages.output,
  planner_provider_error: messages.generic, planning_graph_failed: messages.generic,
  decision_context_invalid: "本次调整所需的行程信息已变化或不完整，请刷新后核对并重新提出要求。原行程仍然保留。",
};

/** Product copy only. Preserve the original code/message on the Run for diagnostics. */
export function planningErrorMessage(message?: string | null, errorCode?: string | null) {
  if (errorCode && Object.prototype.hasOwnProperty.call(codes,errorCode)) return codes[errorCode];
  const detail = message?.trim() ?? "";
  if (/provider could not be reached|(?:planner|provider).*unavailable|fetch failed|Failed to fetch/i.test(detail)) return messages.network;
  if (/route_travel_time_conflict/.test(detail)) return "这次安排的交通时间不足，方案未保存。请尝试减少当天地点，或要求预留更多交通时间。";
  if (/empty_initial_plan|initial_places_unavailable/.test(detail)) return "暂时没有生成可用地点安排。请重试，或先添加感兴趣的地点再规划。";
  if (/candidate plan still violates constraints/.test(detail)) return messages.constraints;
  if (/credentials.*rejected|not configured|permission denied|cannot use the configured model|authentication failed/i.test(detail)) return messages.configuration;
  if (/quota|配额|429|rate limit/i.test(detail)) return messages.quota;
  if (/timeout|timed out|超时/i.test(detail)) return messages.timeout;
  if (/could not be parsed|incomplete.output|did not return a complete plan/i.test(detail)) return messages.output;
  // Chinese business feedback can explain a useful next action. Stack traces,
  // SQL, opaque IDs and internal identifiers are diagnostics rather than copy.
  if (/[\u3400-\u9fff]/.test(detail) && !/Traceback|\b(?:Error|Exception|SELECT|INSERT|UPDATE|DELETE)\b|https?:\/\/|[a-z]+_[a-z_]+|[0-9a-f]{8}-[0-9a-f-]{27}/i.test(detail)) return detail;
  return messages.generic;
}
