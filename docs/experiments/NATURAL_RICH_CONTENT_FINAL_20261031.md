# 自然图文混排剩余验收

结论：**NO-GO，未部署3000**。本轮业务提交aefdc02，仍在codex/natural-rich-content。没有控制用户桌面浏览器，未操作3002、推送GitHub或写正式旅行数据。原工作区备份清单逐项哈希差异0。

## 本轮实际证据

独立无头Edge进程、独立临时浏览器配置，加载正式Web组件构建。HTTP会话响应来自上一轮真实模型/高德/Commons消息记录和本轮两次成功的共享回答调用，不是实时SQL API；外部Commons图片与高德地图均真实请求。不得将此层级称为完整端到端发布验收。

证据目录：artifacts/rich-content-final-20261031。browser-report.json为六组实际浏览器结果，browser-checks.json区分重载正文/图片URL、移动端溢出、坏图正文保留等检查。每组有desktop/mobile截图；图片组还有failed截图。页面重载时只从固定会话响应恢复，不发模型/搜图请求；尚未重新验证SQL持久化恢复。

| 场景 | 实际结果与层级 |
|---|---|
| 苏州园林 | destination-recheck-desktop.png：远香堂照片位于对应园林说明b1之后；实际加载成功，桌面480×320，移动端无横向溢出，署名入口可展开 |
| 地图 | map-recheck-desktop.png：拙政园/平江路高德点位图实际显示，文字位置参考限定可见；canvas/地图层加载，非仅JSON |
| 情绪 | feelings-first-desktop.png：0图片、0地图、0建议按钮；重用实际回答正文，通过当前媒体策略重投影 |
| 食物 | food-first-desktop.png：正文正常，无图；原回答将两个主题在比较段/建议段重复提及，没有唯一专门解释段，继续正确省略。没有放松Commons来源要求，不能宣称食物发现成功 |
| 刷新 | 六组正文DOM与资源URL重载一致；图片署名展开状态不属于正文。地图异步加载完成后比较；无后端搜图动作 |
| 移动/坏图 | 390×844六组无横向溢出。图片模拟网络失败后消失，DOM正文与保存text_blocks逐项一致，无大空洞 |

图片记录见destination-recheck.json：image-0绑定b1，Commons文件8222353，File:Yuanxiangtang of Zhuozhengyuan Suzhou 4th Aug 2006.jpg；SHA1 365b21090cd2485c896ec3f830a23da5a7c50c2e；作者外史公（Liu Runen），CC BY 3.0。来源页与许可URL、匹配证据随消息保留，未加入静态图库。

## 必要修复

1. 重复提及主题时，若仅一段以精确主题开头作解释，允许优先该段；多个主题解释段打平时仍省略。只变定位，不变来源准入。
2. 情绪消息已抑制图片，但旧suggestions仍显示按钮；新增持久化suppress_suggestions并用于两类建议附件，保留正文与内部业务数据，不改意图识别/规划。

最终定向后端34通过（无SQL），Web45通过，typecheck/build通过。前轮120后端含SQL检查仅为历史证据，本轮因Docker不可用未重跑SQL，不能合并成新通过数字。

## Planner同输入基线对照

selector-baseline-compare.json：冻结原始message、history、ContextEnvelope、模型响应与配置，分别执行02e0d8b和HEAD的真实select_capabilities及validate_decision，不做新模型调用。相关planning_continuation/commands/selection_repair与基线无差异。

两版均在select_capabilities→validate_decision→planning_continuation.bind_followup第37行抛出同样ValueError。pending_request_id一致，模型followup_quote却只引用“继续刚才…”子句，未覆盖含预算说明的完整当前message；违反既有完整原文绑定检查，发生在候选发布及媒体收尾之前。确认为原输出在基线也被拒绝的独立问题；没有放宽权限，也没有修改Planner逻辑。这是冻结provider输出对照，不声称两次实模行为必然相同。

## 三路径层级

- 普通Chat：前轮真实模型/API/SQL记录，本轮实际组件/外部媒体/刷新/移动验收；本轮未实时走隔离SQL。
- 候选咨询：复用既有真实有效候选快照（artifacts/candidate-consistency-20261031/target.json，v2绑定），本轮一次成功实模shared_answer调用，prepare收尾和浏览器正常；模型选择无图片。记录candidate-consultation.json，不经过新候选发布或SQL。
- 发布后回答：相同快照构造现有completed_context，一次成功实模shared_answer调用，prepare和浏览器正常，模型选择无图片。记录post-publication-answer.json；不是本轮Planner完整生成/修改→发布→收尾链路。
- 首次共享回答尝试因主机代理地址未转换而连接失败，修正验收脚本proxy host后成功；未改模型输出或反复挑成功样本。失败未计通过。

## 仍未通过的必要门禁

Docker Desktop启动后引擎持续无响应；多次8/15秒限时docker info/version失败，runtime-gate.json记录最后结果。未做重置、强制关闭WSL、删除数据或扩大系统修复。原3000运行状态本轮无法重新核验，不能声称当前仍健康。

因此未恢复隔离PG备份，未重新完成真实SQL历史恢复/并发检查、有效候选实际发布后的媒体交付，也无法构建核对并发布3000镜像。保留未部署状态，未创建新发布版或执行回滚。继续验收需要Docker引擎恢复；既有Planner绑定问题单独记录，不作为扩展改造授权。
