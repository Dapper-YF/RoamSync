# Latest Handoff

## Snapshot
VERIFIED 用户已采用可撤销preview/committed/rejected/interrupted契约，先前“所有前缀不可撤销”的阻断不再适用。实现5b6e65e基于5b5eaf4/9defa30/bb4b5cf，分支codex/thinking-natural-stream；main17de7b2未动。A与B在下述范围GO，当前整包未部署：新建候选真实回归仍未通过。不是终局过滤阻断。详见docs/experiments/REVOCABLE_PREVIEW_20261102.md。

## Current Freeze / Rehearsal Status
VERIFIED A：保留实际事件Thinking、candidate/answer快照、reset/取消分离、旧请求及版本保护。B：普通无工具/无来源/无候选/无业务执行直答，可在调用前资格通过后从真实GLM正文增量提取完整句，经适用本地控制发送preview；严格等价原请求的单一无工具任务可透传，多任务不支持。UI标注未确认，终态拒绝/异常/取消清除；临时正文不写历史，最终完整校验保留，正式结果可明确替换预览。不声称零暴露。无第二模型/新Agent/新表。C：复杂回答仍原子提交，不改Planner、Validator、CAS、正式保存、地图、图片发现或布局。

## Prior milestone baseline (before shadow split)
正式保留ea84c04镜像，API/Worker24a7bd106710、Web4f53a4647b9b。收尾查得这些容器已于2026-11-02 05:31 UTC停止；本轮没有重启或替换，不能称3000在线。旧回滚材料E:/Study/RoamSync-backups/media-delivery-20261101保留；未发布无需回滚。未操作3002/推送/正式保存/正式旅行；原73项用户文件保留，尤其dirty启动脚本及未发布companion_answer_stage没有纳入提交。

## Prior verification
MEASURED 后端定向140通过；Web全量57文件364项通过。真实GLM/隔离PG/Edge：普通苏州慢逛咨询首正文8.415s、preview8.489s、浏览器可读8.494s、回答模型完成16.034s、持久化16.120s、done16.152s；提前约7.54s，消息节点1，刷新一致。真实候选只读v2不变，局部修改v2→v3/第一天不变，右侧19.488s接收、done29.323s。9份最终SQL/正文/text_blocks一致，隔离旅行0。确定性Provider过滤/非法尾部/网络/超时及浏览器拒绝/中断/断线/最终替换通过，迟到预览不重现。真实Commons图、署名/许可/插入/刷新/失败保正文通过。

## Prior blockers (historical)
当前具体限制：双问句被现有选择器拆成2任务、部分失败，无预览；新建候选及一次明确时间确认仍要求游玩窗口，没有生成成功，不冒充回归通过。相关Planner业务模块与正式版无diff，但未做同输入旧版生成对照，不能证明非回归；不扩大本轮改动。旧版单问句隔离对照正文SSE最早17.811s（模型已完成），新版8.494s且早于完成；模型有波动，旧DOM探针只命中最终节点，不能报稳定加速倍数。没有证明所有长文/旅游咨询均流式。

## Interview framing
原始成功与失败证据保留artifacts/preview-stream-20261102（忽略目录），不提交私有历史。A/B成果可复用且限定场景验收通过；当前整包发布暂缓，不能将范围GO写成全产品GO。停止本项，等待用户验收/后续指令，不自动开发地图、UI或来源绑定。
