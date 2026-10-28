# Latest Handoff

## Snapshot

本轮产品229db3631266已合正式main并部署3000，启动/三制品核对通过，证据artifacts/release-verification/20261028-111727-715.json。用户新截图两次增加景点均模型正常完成却被约束检查拒绝：CandidateSchedule与持久化DraftScheduleConstraints跨类型对象比较必定不等，现比较完整字段值。旧指定活动按ref/核心内容/顺序保留、原来源及每日窗口由服务端携带，新增明确地点不再被旧列表完全相等误拒；同名地点按新鲜provider分类排除行政/道路等地图标注，真正多景区歧义仍保留。旧draft所有4项均AI建议，失败模型完整plan未留存，不宣称恢复实际字段diff。仅AST/构建/正式启动，无测试/模型/浏览器验收；实际效果待用户3000重试，不销项。Web复用448f8e6同产物，真实数据未重置，临时分支删除，只有正式worktree。

本轮产品c5090c8已合main并部署3000，正式启动/三制品确认通过，证据artifacts/release-verification/20261028-105114-522.json。用户“我确定按这个方案来”原先direct/stable_knowledge，无publish/reprepare，旧draft v1/stale、pending_generation缺失。现确认讨论方案绑定当前candidate预览再生成，带同topic用户调整+上一条助手提议（不作事实/保存授权），wire固定原schedule，缺generate拒绝口头成功。本轮只改后端，Web复用448f8e6制品；未跑模型/浏览器/测试，实际效果由用户3000验收，不销项。临时分支已删除，无新增测试环境。

本轮布局产品448f8e6已合main并部署3000，临时分支删除，正式启动/制品核对通过（artifacts/release-verification/20261028-102815-806.json）。此前520px抽屉强塞双列、全页workspace缺高度，且handbook/discovery/TravelAssistant各有!important互盖；现集中AssistantLayout.css，删除旧尺寸覆盖，按面板实际宽度不足740改上下，宽屏行程抽屉同步扩宽，补完整高度链。仅typecheck/build/启动，不运行浏览器/模型/测试；实际布局待用户验收。后端复用上一版同一镜像，代码/真实数据不变。

本轮用户连云港反馈批产品f0de638已合main并部署3000。候选调整只聊不改、消息延迟、侧边竖卡及内部文案补丁已上线，待用户亲自验收。本轮未跑测试/模型/浏览器，仅语法/typecheck/build/正式启动及版本确认通过；证据artifacts/release-verification/20261028-101812-683.json。候选数量/节奏变更绑定owner/topic/current draft/version预览生成，新prepared/hash；明确采用流程不变。新消息optimistic按ID去重；桌面右侧竖卡/窄屏上下，删除通用核实清单。临时分支删除，无新增环境，不因构建通过标为验收通过。

2026-10-28第一批定点修复产品00029f1已合main并部署正式3000，临时分支已删除。只修省元预算与天数接续、可选卡枚举导致整答失败、追问主题错配。用户亲自验收，本轮未跑测试/模型/浏览器验收，仅语法/typecheck/build/启动与版本确认通过。正式发布证据artifacts/release-verification/20261028-094000-320.json，构建build-first-chat-batch-00029f1/build.json明确tests_requested=false。两个美食失败原模型均completed/stop，根因suggestions[].suggestion_type枚举；完整JSON/正文/来源检查保留。实际效果待用户验收，其余问题不追加修改，正式数据未重置。

2026-10-28。用户要求审查原37问题已完成/未完成，最终验收必须正式工作区及3000实际成立。唯一源码E:/Study/RoamSync，不新副本/工作树、不push、不写Obsidian。同目录并行只读审查由errors_complete、network_diagnose、weather_complete完成，root独占Git/Docker/发布。

## Current Freeze / Rehearsal Status

VERIFIED产品16fcb45已部署正式API/Worker/Web，Docker再次退出255后本轮按同镜像恢复。3000/8000健康200；release-verification/20261028-081939-126.json三制品输入全匹配。封存最终题仍未读，留整个产品最终冻结，不能当阶段1发布前置。唯一演练4容器/network现已删，无持久测试卷，额外worktree0。阶段1未整体验收，阶段2/3未完成。

## Prior milestone baseline (before shadow split)

30565d5基线成都三天0活动；A/B/C/D/Stage6/候选预览/导航已整合，322f553跨日保护已移植。53旧目录/62refs/21无Git变体已恢复核验退出，archive一处。旧原型不整页搬回；正式卷/init/其他项目保留。已清历史226和明确30中间镜像，近期中间镜像仍须按ID核对引用收尾。

## Prior verification

16f工程后端2615+38=2653/Web336/type/build通过，全部来自正式目录固定构建。真实演练成都两turn→3天7站→人民公园90改75→采用回读，其他6站字段不变；泉州两轮/南昌800比较和拆分各题一次通过，非独立评分。收藏两turn已不追问城市但午餐二选一仍needs_input零活动。20a原ID空Trip恢复/公交48分钟接20分钟/住宿日期归档演练成功仍不代替正式验收。

MEASURED本轮正式180旅行/日程与发布前完全不变，production-read-20261028-082055.json。正式原成都聊天常驻表单已删/编辑按钮可见/无旧错误图；原空旅行有待生成状态、入口、预算及无假城市封面；跨阶段搜索找到原ID；景德镇24→48→详情→返回保留条件和48项，无跳主页。未在正式创建演示Trip或提交旅行变更。

## Prior blockers (historical)

本轮正式B04旧会话恢复循环：global缓存指向绑定Trip的session，TravelAssistant459-474未迁移scope，296重连重复失败；手动历史选择原成都可读。截图formal-session-restore-error-20261028.png，未修复。

仍未完成：D03预览隐藏模型note采用后又写入；C03图片主要终态出现；E02正式景点美食混住宿/文化召回缺失，第二批标题不对外开放仍普通显示（未确认实际关闭）；E04陌生地点简介兴趣停留未知；E06二选一映射、默认50收藏无分页；D09旧Trip缺center不自动解城市；F01新source amap与自动收据AMap POI不匹配、开放证据窄、天气自动正链未过；F02自然语言偏好/预约note保守；G正式窄屏全任务未过。完整37项以docs/PRODUCT_REPAIR.md新顶表为真源。

## Interview framing

最终通过须正式main源码、正式三服务版本一致、3000用户任务成功。隔离数据只承载迁移/破坏性/批量写入验证且从正式目录运行，不能以其他工作区或演练成功替代。先修会话恢复/预览保存一致性，再补正式日期→候选→修改→采用→刷新/停止/编辑/路线。用户本轮是状态审查，勿声称已完成阶段1。

备份集中E:/Study/RoamSync-deployment-backups/product-repair-stage1；database-release.dump SHA e33ce82eefff7fb60456ea2c70c99c0cbdc59dce3e28eb8f5eeed80296a8bc3d。16f同产物0038→0039旧表hash不变；81e兼容回滚只读演练过（Worker仅模块/ORM读非claim）。回滚只换镜像、不倒灌DB。f116不兼容新RunDTO，不能作为正常恢复基线。
