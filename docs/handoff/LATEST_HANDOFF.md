# Latest Handoff

## Snapshot

最新正式验收未通过：用户观看可见浏览器，产品7a19112。新会话两天连云港/800/明天首次直接失败（模型completed，candidate_command.plan结构value_error，具体不变量日志缺失）。旧候选改公交擅自渔湾换孔望山且仍超时；指定第二天替换、第一天删除成功，保留另一天，得到ready4站。但“能不能第二天再加一个、第一天不变”误判保护日期未更新；保存4站因地点/费用/路线变化失败，未展示新完整预览；刷新恢复旧未保存卡又可保存。保存回读/备注一致性未达到。证据formal-browser-20261028-diagnostics.json及5张formal-*-20261028.jpg。本次不改业务代码、不覆盖首次失败；下一批优先以上真实阻塞，不把已上线当通过。

2026-10-28。唯一正式源码E:/Study/RoamSync，main。最终产品7a19112a3868已合main并部署3000；API/Worker/Web源码与制品核对通过，证据artifacts/release-verification/20261028-162713-493.json。临时分支已删，只有正式worktree，无新增测试环境。用户亲自验收，本轮只AST/typecheck/build/启动和版本检查，未跑测试、模型或浏览器；不标记用户任务通过。

本批：明确增删换及礼貌疑问请求进入候选更新；多地点下模糊指代追问名称。第N天请求保留其他天原项目并禁止后续自动删减它们，路线时刻仍走准备核验。明确交通选择同步wire/service约束，长步行建议可回复改公交/自驾接续；默认walk仍保留，尚未自动选择交通。候选状态绑定会话/请求/版本，失败保留旧卡；回复区分blocked草案与ready，提供新增/移除/交通摘要。公开备注统一为预览中的审核简介；保存不再附加隐藏模型note与费用诊断。旧含隐藏备注的prepared须先更新，不静默改hash，原草稿及要求记录保留。

收尾静态审查修复：不要删除/别换不解除旧指定活动；保持原样的日期不贡献可编辑范围。单日交通改变因底层整趟统一mode需澄清，不静默扩全趟。构建build-candidate-flow-completion前后端、build-candidate-flow-final及build-candidate-scope-final后端均exit0/tests_requested=false；最终Web复用同源码制品。70d50e7中间后端镜像/标签已移除，当前和前一正式版保留。

## Current Freeze / Rehearsal Status

阶段1未整体验收，阶段2/3未完成；封存最终题未读。正式数据未重置，未注入演示行程。最终效果必须用户在正式3000成立，其他工作区或隔离演练不能替代。本轮没有GitHub同步授权，不push、不建源码副本、不写Obsidian。

## Prior milestone baseline (before shadow split)

原30565d5成都3天0活动；A/B/C/D/Stage6、候选预览、导航、322f553跨日保护已整合。53旧目录/62refs/21变体已恢复核验后退出，archive一处。正式卷、init、其他项目保留；不全局Docker清理。

## Prior verification

16f历史工程后端2653/Web336与部分真实演练成功，不当产品验收。正式此前180旅行逐ID快照无变化，证据production-read-20261028-082055.json；本批没有重复扫描或写入真实旅行。正式已核实的删除常驻地点表单、空旅行状态、无假城市封面、列表跨阶段搜索、探索24到48详情返回，范围见docs/PRODUCT_REPAIR.md。

229db36已修CandidateSchedule与DraftScheduleConstraints跨类比较必定失败及同名地图标注阻塞；c5090c8绑定确认讨论方案生成新候选；448f8e6集中助手高度/宽度CSS；均上线但不因构建通过视作用户验收。

## Prior blockers (historical)

仍有：旧global缓存恢复绑定Trip会话循环；复杂时段级替换/指代和完整自然对话调整可靠性未验；图片仍主要终态出现；探索混住宿/文化召回缺口、陌生地点详情贫乏；收藏默认50无分页及二选一映射；旧旅行缺城市中心；天气来源名/opening证据限制与自动正链未过；自然语言偏好/预约理解；窄屏全任务。D03隐藏note路径已本批修代码，仍待正式保存回读。完整37项以台账为准，不宣称全部完成。

## Interview framing

下一步由用户在3000试生成→增景点→指定日替换→改交通→采用→刷新，反馈后按实际失败继续小批修。不得靠重复重试只留成功，不把接口完成等同用户任务完成。备份统一E:/Study/RoamSync-deployment-backups/product-repair-stage1，回滚只换兼容镜像，不倒灌DB覆盖用户新数据。
