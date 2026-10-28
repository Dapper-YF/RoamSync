# Latest Handoff

## Snapshot

2026-10-28，本批产品f4f7cdf已合正式main，已发布正式3000，API/Worker/Web源码制品匹配，证据release-verification/20261028-170444-735.json。修复正式浏览器失败的确定代码根因：能不能内部否定误判；单纯交通请求重选/纠错替换景点；来源变化仅operation失效、会话旧ready刷新复活。交通编辑复用完整旧plan、只重算mode路线，不删换景点；原绑定adjustment保持日范围。保存失败持久失效，按原Draft准备新完整预览、CAS发布、新确认；旧needs_review同样可恢复。不绕过hash/Accept、不自动保存。

首次新规划历史仅plan.value_error，具体不变量未记录，不能断言已根治。生成wire补已有时长/interval及连续day序约束，新增有限错误码。旧正式selector同请求只读一次成功不能覆盖首次失败。安全诊断仅字段名不含原始内容。

官方源码针对181通过，旧操作恢复最终39保存回归通过，证据candidate-root-fixes.xml / candidate-save-final.xml。Windows首次PG测试受Proactor不兼容失败，使用Selector后运行。唯一tmpfs测试容器已停止自动删除，无持久测试卷；无额外worktree、短分支删除。DB备份database-candidate-fixes.dump在既有发布备份位置已验证目录，不恢复正式DB。无GitHub推送。

正式新会话同原请求首次生成候选（截图见浏览器观察），仍待补充，未验证采用全链。随后外部中断后全部Docker容器停止、3000/8000拒绝连接；已用同f4f7cdf恢复服务并核对源码制品（20261028-212137-605.json），不归因于业务代码。恢复后浏览器回读同一4地点草案，第一天桃花涧超时仍blocked。改公交正式首测保留全部4地点，第一天花果山→桃花涧由338分钟步行改129分钟公交，17:39结束；但第二天孔望山身份不明确/过期阻塞，尚未保存。截图formal-transport-preserved-f4f7cdf.jpg。剩余浏览器复核尚未完成。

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
