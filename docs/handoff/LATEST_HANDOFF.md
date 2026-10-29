# Latest Handoff

## Snapshot
2026-10-29，50f31ff已发布本机Docker开发3000。API/Worker匹配该提交；Web额外保留原成都演示7文件，哈希与上一运行Web一致，不能称纯提交构建。工作室Windows服务器E:/projects/RoamSync的3002未更新。未推送。记录：docs/experiments/RELEASE_50F31FF_20261029.md。

## Current Freeze / Rehearsal Status
VERIFIED 发布镜像运行与构建清单核对通过、健康200；181条原旅行可读，旅行/日程/活动/留白/偏好表指纹未变；成都演示3天9活动保留，原未提交patch未变。会话和后台proactive检查记录因正常访问变化。
完整数据库备份已在临时数据库恢复并比较全部表成功。新旧迁移输入一致，0039无变化。上一API/Web/Worker镜像及备份保留，可用已有rollback-release.py恢复镜像、保留当前数据，不执行降级/自动覆盖dump。
正式3000新会话普通咨询正常，无候选或规划Run。单owner系统无独立测试账号；写入检查在相同发布镜像/模型/地点配置、repair-acceptance身份和tmpfs独立库17400完成。临时资源已清理，正式3000保持运行。

## Prior milestone baseline (before shadow split)
50f31ff在本地main；上批两段苏州对话经过修复/重试后完成生成、新增、保存、刷新，属于恢复成功。Web11和后端3项失败均在原HEAD复现并处置。详细证据见CONVERSATION_BROWSER_20261029.md。

## Prior verification
MEASURED 本次发布一次链首次生成6站ready，第二天新增可园为7站，第一天stops/routes/windows不变；同一Draft版本+1。保存刷新后7地点及4用餐窗口与预览一致，无中途代码修补。
另提交过期页面绑定，failed/not_applied且无模型调用，正式日程不变，页面保留已保存入口；回执不返回工作候选，不能宣称candidate逐字段保留。原失败断言记录保留。
证据artifacts/release-50f31ff-20261029中的runtime-binding、release-checks、data-preservation、smoke-edit-checks、smoke-saved-checks和截图。运行镜像相同，但完整写入链未在正式旅行库重复执行。
复用上批后端2728/专用40/Web342通过；本次仅构建/类型检查，不重复全套测试。发布不代表产品整体验收。

## Prior blockers (historical)
日期区间提取、默认步行质量、短距公交恢复、通用图片仍为独立缺口。自然决策/探索/建议引用和长期暂停恢复未完成。3002未发布。
有限代码核实：工作候选采用直接构造draft_promotion Run/Revision经Validator/Accept；正式Trip规划排队交给Worker/Graph。两者共享正式写入边界和requirement_records，但同一句新增的跨路径语义及任意聊天条件继承尚未实证等价；不为形式合并Graph。
本轮发布任务结束，下一批另定一个明确用户可感知问题，不继续扩展场景或功能。

## Interview framing
可展示约束/版本检查、真实生成修改保存、数据保护和发布镜像证据。不能宣称全部Chat/Planner贯通、跨城市稳定或产品验收完成。
