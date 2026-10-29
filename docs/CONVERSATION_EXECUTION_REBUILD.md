# 对话执行改造：基线与实施台账

日期：2026-10-29。结论：**产品未验收，阶段 0 已取得代码和运行证据，阶段 1 首批源码修复已验证，尚未发布。**
本文件不是架构验收通过证明，也不替代 AGENT_ARCHITECTURE.md。

本批收尾：后端主集2728、专用集40、Web342通过，类型检查/构建通过。
两条真实苏州对话完成新增、保存、刷新，第一天逐字段不变；均经历修复/重试，不能视为稳定首次成功。
正式3000未发布，隔离资源已清理。本批停止扩展图片、Planner和新验收对话。
最新证据与未解决问题以 [浏览器记录](experiments/CONVERSATION_BROWSER_20261029.md) 和交接为准；下文保留之前失败与各批过程，不代表最终回归仍失败。

## 产品契约（已决定，尚未全部实现）

目标：在持续对话中理解当前旅行目标，选择适当能力，并在用户授权范围内推进任务。

- 探索上下文、工作方案、正式行程是产品状态，不要求新增三套完整存储。
- 探索可以发生在已存在方案之后。询问城市不代表切换目的地；确认目的地不自动授权生成或保存。
- 用户事实、暂时兴趣、明确决定和系统推测分开处理；推测不能自动成为硬约束。
- 本轮行为可以是回答、建议、澄清、执行或必要组合；规划是被调用能力，不是所有聊天的入口。
- 授权范围与计算范围分离；可以重新计算受影响时间和路线，不能擅自删景点或放宽预算。
- 工作版本内部持久化与正式保存分离。正式写入仍使用已有 Validator/Accept。
- Conversation ID 隔离消息和未完成操作；共享旅行身份允许恢复已确认方案和条件。
- 版本引用不授予执行权限。执行需要当前用户授权；建议引用必须绑定建议及基础版本。

## 0. 正式源码与运行版本

| 对象 | 已核实事实 | 证据 |
|---|---|---|
| 官方源码 | E:/Study/RoamSync，开始时 HEAD e2679989817f4ed4609e14e03b162242b0634c42，有未提交修改 | AGENTS.md；git status；git log |
| 当前聊天工作目录 | C:/Users/Dapper/Documents/多智能体旅游规划，历史副本 | 根目录旧 backend；apply-roamsync-stage.py 指向 E:/Study/RoamSync |
| staged | 历史增量文件，不能视为部署版本 | roamsync-staged 与正式模块数量、内容不同 |
| API / Worker | 同一 image sha256:97efbb929dbf79ed843625ccc0b691bc331a0f59efa6ce4dd29a582bbac6fc14；与开始时工作区不完全相同 | artifacts/conversation-rebuild-20261029/runtime-before.json |
| Web | 运行输入和构建产物匹配开始时工作区 | 同上，Web passed=true |
| Compose 来源 | E:/Study/RoamSync/compose.yaml | docker inspect 的 compose.project.config_files / working_dir |

API/Worker 核验差异：assistant_capabilities.py、assistant_turn.py、conversation_candidate 的 service/edit_effect/place_choices、candidate_refresh.py 和 migrations/script.py.mako。不能用工作区测试替代运行版本验收。
开始时已有修改保留；本轮不覆盖演示数据、图片或其他改动，不在历史副本应用 staged，不重置数据卷。

### 已复现的真实对话

通过正式 3000 的代理创建一个全新测试会话，输入：
“你好呀，周末想找个地方慢慢逛，吃点好吃的，苏州适合放松吗？”

实际响应重复三次“建议：那就先休息，不必再加一处。”；execution_summary 标记 complete，answer_attempts=0。
运行使用真实 glm-5.3-flash，只有咨询，没有授权生成或保存，响应 trip/run/pending 未创建旅行执行链。
证据：artifacts/conversation-rebuild-20261029/runtime-consultation-before.json；复现脚本 probe_runtime.py。
这证明当前问题可在独立新会话出现，并存在跳过回答模型的固定回复路径；不证明所有会话隔离路径正确。

## 1. 请求链与事实归属

真实页面链路：TravelAssistant.submit → productAssistantContext → POST assistant/sessions/{id}/messages/stream
→ assistant_routes.stream_message_endpoint → session_events → assistant_service.send_message
→ assistant_turn.semantic_turn → restore_context / memory / saved read / current_draft
→ select_capabilities + validate_decision → 回答、候选操作或正式规划分支。

正式复现使用同一 send_message 的非流式 messages 入口，**没有验证浏览器 SSE 展示**。

候选修改：build_candidate → resolve_plan / prepare → publish_candidate。
publish_candidate 锁定旧 Draft 版本和会话签名，在同一事务写 Draft、PreparedPlan、pending presentation 和候选回复。
候选保存：decide_candidate → confirm_atomic → resume → 既有正式规划校验/采用流程。
正式 Trip 修改：send_message 返回/创建 PlanningRun → Worker → planning_graph → Revision → Validator/Accept。

| 状态 | 当前事实来源 | 身份/绑定 | 风险与后续方向 |
|---|---|---|---|
| 探索与条件 | AssistantSession.messages.context.conversation_memory、requirement_records | session + topic + 原始消息 | 城市咨询和明确决定仍有规则耦合，阶段 2 统一决策 |
| 工作候选 | Draft.plan；PreparedPlan 为准备结果；pending_action.presentation 为展示投影 | owner/topic/draft/version/prepared/hash | 必须核对展示与读取版本；禁止按 ID 偷换最新版本 |
| 正式行程 | Trip/DayPlan/Activity 等既有表 | trip + version | 继续使用原有写入边界 |
| 未完成操作 | pending_action、pending_generation、PlanningRun | 现有多种绑定 | 阶段 2 明确操作身份与恢复语义，避免复制权限 |
| 最近建议 | 消息、建议引用与 source registry | 消息及来源片段 | 仍需统一可执行建议与适用基础版本 |

第一阶段剩余关键缺口：浏览器聊天请求未显式提交候选展示 hash/版本；新旧标签页可能看到不同版本。
后端 Draft 版本校验只解决“服务端发布版本与数据库最新 Draft 不一致”，不能声称浏览器闭环已完成。

## 2. 架构证据审计（限定本次对话执行范围）

| 规则项 | 来源 / 文件 | 验证与实际结果 | 状态 |
|---|---|---|---|
| 输入校验与路由 | FastAPI/Pydantic；assistant_routes.py | MessageInput UUID、长度、ContextEnvelope | 静态已核实 |
| 业务编排 | assistant_service.py / assistant_turn.py | 语义、状态装载和操作分支并存；不是统一决策循环 | 未验收 |
| 数据边界 | conversation_candidate/service.py | 发布事务和 CAS 已有；current_draft 原先未比较展示版本 | 首批修复 |
| 注入 | assistant_routes.get_place_port；integration_runtime.py | Depends 提供端口；app.state 装配服务 | 静态已核实 |
| 中间件与授权 | integration_runtime.local_boundary | 本地 token / device owner；直连 API history 返回 401 | 有运行证据，完整边界未验收 |
| 异常处理 | main.py handlers、assistant_routes.respond、assistant_stream | 409/422、流式 error、语义 failure bundle 多种协议 | 未统一，未验收 |
| 配置 | config.py、compose.yaml、.env.example | 不输出密钥；正式与测试 Compose 分离 | 静态已核实 |
| 日志/诊断 | assistant_reliability.py | correlation_id、selection、answer_status、events；真实错误回答仍记 complete | 完成状态不能代表任务成功 |

### 目录责任

| 目录 | 应放内容 | 禁止事项 | 来源 |
|---|---|---|---|
| backend/app/conversation_candidate | 候选绑定、准备、投影与发布 | 绕过既有正式 Accept 写 Trip | 业务自定义 |
| backend/app/draft_promotion | 准备版本确认与既有正式保存衔接 | 用聊天承诺冒充保存成功 | 业务自定义 |
| backend/app/drafts | Draft 契约和版本存储 | 增建平行正式行程体系 | 业务自定义 |
| backend/app/assistant_* | 会话上下文、能力编排、响应 | 从模型自由文本直接写正式表 | 业务自定义；目前职责较分散 |
| web/src/product | 交互、卡片及执行反馈 | 把乐观反馈视为服务端成功 | 业务自定义 |
| backend/tests | 确定性及专用数据库验证 | 连接正式数据库跑 pytest | 项目测试规范 |

最小真实请求：GET /health/ready → main.ready → Depends(get_session) → SELECT 1 → HealthResponse。
这一请求直接在路由执行 SQL，没有独立业务层，适用于就绪探针；不能由此推断复杂业务已分层。

### 响应协议检查

| 场景 | 请求 / 实际结果 | 状态 |
|---|---|---|
| 健康对象 | GET 8000/health/live 200 {status:ok}；ready 200 {status:ready} | 已验证 |
| 创建新对话 | POST 3000/api/v1/assistant/sessions 200，空消息/空 trip | 已验证，仅测试会话 |
| 对话返回 | POST messages 200，session 对象及失败语义回复 | HTTP 成功不代表产品成功 |
| 未授权 | GET 8000/api/v1/assistant/sessions 401 detail.code=unauthorized | 已验证 |
| 分页/空列表/详情 404/字段 422/禁止来源 403/系统 500 | 本轮未逐场景调用 | 未验收 |

框架复用：FastAPI 路由/Depends/HTTPException、Pydantic 契约、SQLAlchemy 事务、Alembic、LangGraph。
自定义边界：ContextEnvelope 负责上下文；TurnDiagnostics 负责执行证据；presentation_digest 负责展示绑定；snapshot_signature 负责会话 CAS。都有实际调用，但相互衔接尚需验收，暂不新增通用框架或多 Agent。

### 运行证据与命令

- 后端依赖：backend 下 `uv sync --frozen`；Dockerfile 区分 production/test。
- 正式启动：`scripts/start-roamsync.ps1`，只有授权发布且版本验证完成才运行。
- 端口：Web localhost:3000；API localhost:8000；正式 PostgreSQL localhost:15432。
- 数据库就绪：`Invoke-WebRequest http://localhost:8000/health/ready`，200；不输出连接凭据。
- 配置族：DATABASE_URL、PLANNER_PROVIDER/API_KEY/BASE_URL/MODEL、AMAP_REST_KEY、受控集成 owner/token；以 .env.example 为准，不抄真实值。
- 测试：`python scripts/run-isolated-tests.py --output artifacts/conversation-rebuild-20261029/isolated`。独立项目/tmpfs，无正式数据卷。
- 原始证据目录：artifacts/conversation-rebuild-20261029；仅保存人工合成的测试对话。
- 当前未收集完整标准访问日志、500 日志；不宣称全架构通过，不生成 BACKEND_ARCHITECTURE_SSOT.md 或基线提交。

## 3. 分批实施与验收

### 第三批源码进展：冲突恢复与迟到响应（未发布）

候选版本冲突的失败消息显示“重新读取候选”，保留原请求到输入框，只读取当前会话，不自动重放操作。
用户核对后主动发送，使用新消息ID与新展示绑定。恢复响应也核对session ID。
聊天流式文字、最终响应、取消后的恢复读取增加scope/session/request身份校验；迟到旧请求不能更新其他会话，旧请求结束不能清理新请求状态。
最终定向组件测试33通过（recovery-chain.log），覆盖冲突→读取→主动发送新绑定、跨旅行迟到结果、错误session响应，以及原聊天/保存测试。
中间一次测试错误地要求空输入时发送按钮可用；移除这个与产品规则冲突的断言，保留返回原对话不展示旧结果断言。该中间失败见recovery-tests.log。
扩大product目录回归64通过/11失败，全部失败集中原有ConversationCandidate.test.tsx（product-regression.log）；本轮未更改该组件/测试。定向数量与扩展数量重叠，不相加。
生产构建通过（web-build.log；最终源码见web-build-final.log）。这些是mock HTTP/SSE组件测试及构建，不是真实浏览器/后端端到端证明。没有发布，阶段1仍未整体验收。

### 第二批源码进展：浏览器展示绑定（未发布）

新增请求观察字段 displayed_candidate，包含 draft_id/version、prepared_id/hash、presentation_hash。
新版前端每次聊天明确发送该引用或null；服务端在模型选择前核对当前owner/topic发布。
失配进入既有candidate_binding_changed失败回执；已有数据库版本和发布CAS检查保留。
历史上下文不继承该引用，引用本身不授予修改/保存权限。旧客户端省略字段仍兼容，不能声称所有客户端均获得此保护。
定向后端43项通过，前端CandidateAssistant 8项通过，TypeScript检查通过。
首次将断言附加到旧地点选择测试时因上下文模式改变未找到按钮；改为独立聊天发送测试后通过，旧测试原行为保留。
没有发布，也没有完成真实多标签浏览器验收。下方“浏览器绑定”实现项已有进展，冲突恢复体验与迟到响应隔离仍待完成。

| 阶段 | 范围 | 完成门槛 | 当前状态 |
|---|---|---|---|
| 0 | 源码/运行核实、调用链与状态归属 | 有版本证据、真实失败和缺口定位 | 本文已记录；非全面架构通过 |
| 1 | 展示绑定、执行校验、发布、回复一致 | 多标签版本、失败保留、真实修改链验证 | 首批后端修复；完整闭环未完成 |
| 2 | 探索、决策循环、建议引用、暂停恢复 | 城市咨询→规划→修改→保存连续完成 | 未实施 |
| 3 | 推荐、路线/节奏与体验 | 多组真实任务达到预先约定标准 | 未实施 |

首批修复：current_draft 校验 owner/topic 后再核对发布 draft_id/draft_version、活动状态，失配进入有诊断的失败回复；禁止静默读取最新版本作为编辑基准。移除 advice_focus=rest 的固定成功回复，保留正常上下文回答链。没有新增表、迁移或正式写入口。
回归证据：新增14项，修复前11失败/3通过，修复后14通过，red.log/green.log。这是确定性回归，不是自然对话验收。

最终补充一项 semantic_turn 回归：版本失配不调用 selector，记录 failed/not_applied、保留原候选，不创建 Trip/Run；新增测试最终15项通过（green-final.log）。
独立 PostgreSQL 全量回归主集2698通过/3失败；专用保存与地点持久化40通过。数量存在覆盖，不与15相加。测试期间源码哈希稳定；临时容器、网络和镜像均已清理（isolated/run.json）。
3项失败都在 test_candidate_route_correction.py：长步行自动裁剪预期、未核实可选点裁剪预期、候选失败文案预期。其直接调用的 repair.py/presentation.py 与 HEAD 一致且本轮未修改；不是已通过项，也不为凑绿修改预期。全套检查结论仍为失败，未发布。
本机真实模型探测因 APIConnectionError/timeout 未完成（local-answer-after.json），不得记为修复后真实体验通过。
随后用运行容器配置，在独立 Python 进程内加载修改后的能力模块（仅内存，不改变 API/Worker 进程或磁盘），对同一合成问题调用真实 selector/answer：得到针对苏州休闲咨询的回答，answer_attempts=1，约12.5秒。NoDatabase 禁止数据库访问。证据 container-answer-after.json / probe_container_answer.py。仅证明回答分派恢复；未核实建议中的地点/人流/体验陈述，不是部署后前端验收或多次可靠性指标。

### 下一批最小改动

1. 在当前聊天请求显式传递展示候选的 ID、版本及 prepared/presentation hash；服务端在模型调用前与持有者/topic/当前发布比对；旧标签页冲突不能自动重放为新版本操作。兼容缺省旧请求必须定义清楚。
2. 回复、候选卡片及失败状态引用同一执行回执；异步结果必须核对会话和请求身份，不能覆盖已切换页面。
3. 对阶段1执行链补充真实后端/浏览器的修改、版本冲突和失败保留验证；单次真实问答不作为黄金路径验收。
4. 明确处置现有3项后端失败和此前记录的11项Web失败，再做正式发布评估。发布前核对已有未提交改动，避免顺带发布未验收功能。

最小可用体验八项均为 **待验收**：自由咨询、明确偏好继承、规划可见、正确版本修改、修改满足要求、失败可恢复、保存刷新一致、独立对话隔离。
保留苏州/杭州连续黄金路径及新用户测试。每轮登记版本、初始状态、请求、目标、差异和结果；重复次数与成功阈值必须在最终验收前冻结，不事后选择成功案例。
