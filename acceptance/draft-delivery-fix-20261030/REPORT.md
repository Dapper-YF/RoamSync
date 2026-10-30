# Chat–Draft 真实失败调查与修复

历史请求：bfb69b73-332f-490a-aaa8-66deca391ff8；会话2d11717d-a5b4-411d-b90d-3eddd58e9b3c。

## 证实的历史事实
正式1c7e975在2026-10-30T15:32:52Z记录draft_dialogue ValueError。数据库末条消息为fallback，preview_ready，5地点；未进入成功回写。没有证据显示SSE或前端覆盖了已通过的解释。
历史日志没有原始模型输出、具体校验拒绝码和完成状态，无法声称准确恢复原调用失败句子。

## 受控重放（不是原调用）
1. replay-original.json：同一真实候选、原上下文，旧代码一次真实GLM；completed后unbound_execution_claim。日期/预算数字及未经证实的规模人流进入正文。
2. replay-fixed-first-failed.json：增加一次修正机会仍两次输出不合规；真实SQL会话标记failed，候选不变。
3. replay-fixed.json：逐句校验后真实GLM一次输出形成可用正文，写入隔离PostgreSQL会话并新事务回读complete。candidate_unchanged=true，Planner调用0。原正式会话未修改。
合计4次解释模型调用，0次新规划；未打开浏览器。

## 修复
带code的ExplanationRejected保留准确拒绝原因。逐句保留经过引用及事实检查的自然解释，拒绝整篇未知证据；不能保证等否定表达不再误判为保证。没有可用解释才有最多一次有界重试。
失败写入dialogue_status=failed和dialogue_failure，成功保存引用、尝试次数、被剔除原因；回写冲突与持久化错误分别记录。原候选、CAS、授权、正式保存保护保持。

## 验证与限制
11项定向检查通过，包含真实PostgreSQL新消息竞争/取消、失败保留、混合查询、一次修正、否定保证、逐句拒绝。第一次测试的拒绝码断言顺序不符已修正；Windows事件循环弃用警告保留。
成功重放正文仍偏日程概述，不能宣称自然体验通过。历史普通聊天含无依据表述，本批未改Chat。文本校验是有限规则，不是完整自然语言事实证明。未验证新的用户Web请求；由用户验收。

## 发布与恢复
业务提交c4e464c。备份E:/Study/RoamSync-deployment-backups/draft-delivery-fix-20261030/database.dump已隔离恢复；previous-images.json用于scripts/rollback-release.py --backup该目录。保留原旅行数据、成都覆盖；不推送、不操作3002。
