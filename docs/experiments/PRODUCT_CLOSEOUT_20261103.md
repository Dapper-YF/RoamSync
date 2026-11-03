# RoamSync 集中收尾台账

本台账是本轮唯一状态记录；原始运行证据保存在忽略目录 `artifacts/closeout-20261103`。真实模型和浏览器测试仅写隔离 PostgreSQL。未操作3002、GitHub或Obsidian。

## 基线与整合

VERIFIED：开始时正式目录在 codex/thinking-natural-stream / 69ab5c3，main=17de7b2。5b6e65e、9684c2f均不是原main祖先。已通过 `git switch main; git merge --ff-only codex/thinking-natural-stream` 整合，无重复cherry-pick。原73项未提交文件单独SHA256留存。旧容器已停止，固定源码/产物核验匹配5b6e65e（API/Worker781d76644224、Web7d9a2bf90756）。

VERIFIED：固定Git归档69ab5c3构建后发布3000，API/Worker/Web核验和健康检查PASS。备份 E:/Study/RoamSync-backups/closeout-20261103/formal.dump 使用只读一致性快照，隔离恢复全表指纹差异0、182条旅行。旧镜像与previous-images.json保留，按既有rollback-release.py回滚应用，不回灌正式数据。

MEASURED：隔离Edge真实苏州咨询首正文3.52s、done9.82s，节点/终态/刷新检查无浏览器错误。build-integration内保存完整构建测试日志。发布后的用户可见检查待后续阶段补充。

旧chat-planner分支4个独有提交中66d00b5为patch等价；其余包含已被正式后续实现替代的ownership/shared-answer变更，不能把旧分支整体合并。正式shared_answer和后续四轮修复、候选一致性修复已存在；保留旧分支及未跟踪companion_answer_stage.py，不覆盖或删除。

| 工作包/原始问题 | 根因与处理 | 定向/真实模型/SQL/浏览器证据 | 正式状态与剩余风险 |
|---|---|---|---|
|1 地图混入重复与错误地点|已复现：真实提问被搜索词来源绑定阻断；源码确认未消歧路线曾把原始搜索结果作为place_cards|map-before.json；先修未确认端点准入|PARTIAL；完整消歧待验证|
|2 聊天阅读空间不足|1366×768正文421px，390×844正文292px；重复顶栏与手机候选占高|layout-before.json，四视口scale=1|进行中|
|3 候选与正式行程层次|复用ConversationCandidate，检查修改摘要和状态|待验收|待完成|
|4 重复询问时间窗口|daily_window_source未覆盖日期限定的裸时间范围|原正式旧新版本同样失败；待修复|待完成|
|5 模型结构波动|已有一次有界严格修复；非空重复day不能删除|待扩展只读诊断字段恢复|待完成|
|6 地名别称来源绑定|literal_search_subject要求字面连续匹配|真实泉州案例进行中|待完成|
|7 路由与多问题|已有read_tasks及授权边界；本轮需真实复验|待验收|待完成|
|8 多轮上下文和修改|已有版本/CAS/锁定与撤销保护|待验收|待完成|
|9 咨询质量|真实回答与动态事实需要分别判断|待验收|待完成|
|10 连续黄金路径|需隔离真实创建/局改/明确保存|待验收|NO-GO，尚不能宣称稳定作品集|

提交以本文件对应Git历史及各阶段独立提交为准；代码合入与生产发布分别记录，未验收的变更不发布。
