# Thinking/SSE 独立能力正式发布

## 结论

VERIFIED 本机3000已发布固定实现5b6e65ec7cb54e341074732ffe8b50b35d1208cd，基于既有Thinking、权威候选/正文快照和受控临时预览。没有新增运行时功能、调整协议、改Planner或重新研究终局过滤。此前22e44ce的整包暂缓结论由本轮限定发布决定取代。

## 停机与恢复

正式Web/Worker/Postgres在2026-11-02 05:31 UTC附近集中停止；Postgres记录fast shutdown并正常关闭，API exit137但OOMKilled=false，停机前健康检查成功。日志不能识别操作者，不能把137直接当作OOM或证明项目故障。用户明确回复“不是有意停机，可以恢复旧版”。确认3000空闲后先用scripts/start-roamsync.ps1 -ReleaseRef ea84c04恢复旧固定镜像；/health/live、/health/ready及Web入口200，源码/产物一致，再开展发布。

## 候选问题旧新版对照

MEASURED 有效对照各一次：从同一个隔离数据库克隆两份数据库，恢复上一轮首次澄清后的原始会话，使用原样确认请求“确认，2026年11月14日当天上午9:00到下午17:00。请现在生成这份候选行程，只预览，不正式保存。”请求字节及初始会话行SHA一致；两容器环境只有DATABASE_URL/LANGGRAPH_DATABASE_URL不同，均真实GLM glm-5.3-flash。

- ea84c04：模型给出重复day_index=[1,1]，被plan_day_sequence校验拒绝，没有候选。
- 5b6e65e：模型进入候选准备，但原时间窗口来源检查拒绝，要求daily_window，没有候选。

两次真实模型的分支差异属于C：输出波动，不能假称旧新版发生相同端到端失败。补充不调用模型的确定性探针：两版select_capabilities函数AST相同，实际构造的模型输入/指令/Schema参数SHA相同；对原确认句、原完整历史、09:00—17:00边界，两版daily_window_source均返回None，answering_window=True时也相同。该识别限制属于B：旧有规则问题。条件/记忆/选择器契约/修复及候选业务模块与旧版无diff；本次差异只增加观察和交付、消息状态收敛，不改变生成请求与候选检查顺序，未发现A类新增业务回归。

对照工具首轮因测试库metadata建表与镜像默认迁移冲突而失败；后续启动重叠使该轮数据不可作为对照，已停止并保留harness-attempt。最终在全新v3克隆、明确直接启动应用、就绪失败即退出条件下取得上述有效样本，未改变问题输入追求成功。

## 门禁与正式浏览器

VERIFIED 原固定实现后端140/Web364及终态撤销、取消、版本保护、候选提前同步证据继续有效；此次运行镜像与已验收源码/产物一致。只扩展现有浏览器脚本的目标URL和预览观察，不改业务实现。

MEASURED 正式旧版同题完成17.30s；旧DOM探针只命中正式节点，不能当作准确首预览时间。正式新版首轮真实苏州咨询6.46s开始显示，预览标识出现，模型完成记录15.269s，done15.416s。为避免把“适合。”两个字当成完整阅读体验，追加一次同题段落观察：首可见5.877s，超过20字的自然段8.091s已实际显示并截图，回答模型完成记录18.085s，answer快照18.144s、done18.155s。浏览器时间从fetch开始，模型诊断从随后服务端turn开始，故8.091s确定早于模型完成；不将两个时钟的毫秒差冒充精确耗时。可读段落包含园林、老街、水巷与细看漏窗等实质内容，来自真实增量。

两次新版消息节点均保持1个；生成时“内容尚未确认”，完成后消失，刷新/服务端最终结果一致，无页面错误。真实3000历史Commons图加载、署名许可、刷新、网络失败保正文在发布前后均通过。正式既有候选v3恢复与刷新一致，无Stop残留、展开Thinking为0；该检查为只读历史恢复，未冒充本轮新候选执行。候选实际提交后提前同步、真实执行进度及解释取消保护沿用同一固定实现上一轮真实隔离回归证据（右侧19.488s，done29.323s），本轮未修改正式候选来重复测试。浏览器首次历史定位误用region角色超时，改用实际aria-label定位后通过，未修改页面。

5份正式消息与SQL逐字段一致，正文与text_blocks一致，无pending。正式182条旅行及全部非会话表指纹保持不变；只有assistant_sessions变化（授权的普通聊天验收）。原73项用户文件SHA差异0。不操作3002、不推送、不正式保存、不扩展地图/UI/Planner任务。

## 发布和回滚

发布命令：scripts/start-roamsync.ps1 -ReleaseRef 5b6e65e；固定Git归档镜像，不纳入dirty启动脚本或未发布模块。API/Worker/Web源码和编译产物核验PASS，健康和Web入口通过。

备份目录E:/Study/RoamSync-backups/thinking-sse-20261102：formal.dump、before.json、after.json、comparison.json、previous-images.json。pg_dump和全表指纹使用同一个只读REPEATABLE READ导出快照；备份在独立、无网络临时Postgres恢复，全表指纹一致。旧ea84c04镜像保留；需要回滚时执行python scripts/rollback-release.py --backup E:/Study/RoamSync-backups/thinking-sse-20261102，仅恢复记录的API/Worker/Web镜像，保留当前数据库，不执行数据回灌。

原始对照、浏览器截图/时序、失败记录和SQL证据在artifacts/thinking-release-20261102，私有内容不入Git。隔离测试服务已停止；正式3000保持新版运行。GO仅指本次Thinking/SSE独立能力，候选创建的时间理解/模型结构波动仍是独立产品问题。完成本项，等待用户验收，不自动开始后续任务。
