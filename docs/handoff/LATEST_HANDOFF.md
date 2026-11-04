# Latest Handoff

## Snapshot
VERIFIED 2026-11-04：P0修复仅在codex/natural-candidate-p0工作树，最终业务aa366bf6e91e3a10b5434717c0e9257cf39e8df7。正式main仍f558ed6，3000业务源码354096d，API/Worker14530b06a9b8、Webae1132b1da1c，未整合/发布。改进PARTIAL，核心完成/发布NO-GO。主报告docs/experiments/NATURAL_CANDIDATE_P0_20261104.md。

## Current Freeze / Rehearsal Status
已提交自然预览与咨询/否定分离；金额原口径和确定性；坏计划之外保留经原句核验事实；原有有界结构纠正补充；每日窗口/体力偏好来源；局改留空进入真实候选流程。无新Agent、无新模型复审、无Schema/CAS/保存权限绕过。最终17条消息固定aa366bf后不再改代码，现已停止模型调用。

## Prior milestone baseline (before shadow split)
旧独立评测1/12、NO-GO不变。本轮为授权后的开发回归，不能改写旧分数。独立工作树基于main f558ed6；B1=3d32bb7、B2=7515d76、B3=aa366bf。保留全部版本失败，不将多版最好表现合成最终通过率。正式3000只读核验，真实写入只在3004/独立PostgreSQL。

## Prior verification
MEASURED真实GLM/AMap：21个合成会话40条用户消息、74次glm-5.3-flash调用，491968 tokens，账单金额未知。7条draft中6条曾ready、1条重复地点blocked；全部v1，4次真实局改0次v2；Trip/promotions均0。青岛/武汉/无预算无锡可创建，厦门/成都一次自然换点后可创建；南京仍无候选，洛阳早期成功但后续失败。成都问重庆不改draft，武汉“这样还不错”不保存，三类咨询反例无候选。最终相关72测试及真实隔离SQL/媒体/流式81测试通过，集合不相加。真实浏览器观察候选及局改失败。原73文件、预存dirty文件、正式35表和8容器不变。

## Prior blockers (historical)
当前P0：自然局改未完成；撤销无锡再改常州后实际输入仍带无锡/旧住宿；自选地点或“下午茶歇”核验阻断候选。厦门局改新增item.source_refs结构错误；武汉明确改动降为文字解释；无锡B2口头说改好但v1未变，B3明确失败。日期冲突通用失败和长步行属P1。条件保留有证据，结构失败恢复到可修改候选的完整链路未通过。媒体/天气未扩项。历史报告封存后有纯空白哈希漂移，来源未知，原ZIP仍匹配封存；未覆盖旧文件，详见主报告。

## Interview framing
不能宣称P0已完成或作品集稳定。可以说明具体预算/预览改进及被真实回归否决发布的过程。3004为未验收隔离版，API镜像924632ddc631，正式3000未更新。主报告和artifacts/natural-candidate-p0-20261104包含完整对话、模型输入输出、SQL与失败分支。未推送、未操作3002/Obsidian、未改正式旅行数据。本轮结束，等待用户与ChatGPT复核，不自动进入盲测或其他开发。
