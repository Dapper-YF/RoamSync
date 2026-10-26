# Latest Handoff

## Snapshot

2026-10-26实施用户批准的三阶段计划；唯一正式源码E:/Study/RoamSync，不新建工作树。短codex分支串行修复，验证后ff main并删除分支，阶段集中发布。统一台账docs/PRODUCT_REPAIR.md。不得写Obsidian；图片本轮仅审核素材；主动调整默认建议，低风险自动采用须逐旅行明确授权。

main=4965d3b，含bb5b4ab跨日只读引用、7f5dd5f会话控制、91df99a日期续接/候选/路线/审核图及4965d3b预算回读修复。当前codex/product-repair根据真实浏览器反例继续修复，尚未发布；3000仍旧版，不能把源码验证说成已交付。

## Current Freeze / Rehearsal Status

真实隔离成都多轮定位并修复天数、预算来源、复合地点、工作流误记要求、完整景区名等问题；没有把重跑当独立评分。4965d3b全套通过后，同产物17400浏览器发现餐饮窗口藏地点、181分钟步行和超时不可采用，已保存会话JSON与candidate-blocked.png，故未发布。演练环境已删除。

当前批次：具体地点不能当窗口；默认步行按地图证据缩减未点名AI建议，保护用户项目/数量/条件，不清空一天；一轮修正仍走原准备链。午餐/晚餐采用可移动12点/17点分配。最新creation-20261026-194941与adoption-20261026-195532通过3天6项、修改105分钟、采用回读，步行路段16/6/5分钟。卡片按天紧凑预览。Worker停止新增会话/最新Run绑定取消，撤销claim；真实PG验证旧Worker不能写、Trip.version不变。

4965d3b固定源码：后端2191、Web275、typecheck/生产构建全通过，backend-final/run.json passed=true且资源清理、源码固定。首次3后端失败、4Web失败与后续修复日志保留。本批定向48后端/33Web/83可靠性等过，仍需新固定提交全套与浏览器重演。

泉州松散轮廓新增Companion只读outline_days，校验已知天数连续完整，逐天地点不因删句消失；无日历/路线/保存权限。预算首轮不能把兴趣匹配当全预算推荐，缺班次/住宿报价时保留出发地、周末与预算边界；分项问答给明确预算分配与准确合计。供应商间歇SSL/连接失败保留，公开401探测直连与配置代理均正常，未擅改代理。最新budget实测执行中。

## Prior milestone baseline (before shadow split)

实施前main30565d5，3000 API/Worker153文件匹配10月22日f116ada，未挂源码；重启不等于重建。正式用户成都3天0活动/0PlanningRun/0安排，旧flexible路径可保存空壳。已有A/B/C/D、Stage6、候选预览和探索导航源码不重复搬。历史2183后端/273Web通过是工程测试，非几千次真人验收；整体原为NO-GO。封存题面未读。

## Prior verification

原审查与37项复现：
C:/Users/Dapper/Documents/多智能体旅游规划/artifacts/review-20261026/REVIEW.md
C:/Users/Dapper/Documents/多智能体旅游规划/artifacts/product-walkthrough-20261026/PRODUCT_REVIEW.md
整合旧证据docs/evidence/parallel-closeout-20261026/integration/。旧外部目录现通过archive manifest恢复，不再直接引用已移除目录。

## Prior blockers (historical)

阶段1剩余：完整套件、陌生城市/预算首轮质量、路线/探索实际操作、停止/编辑/历史/刷新完整浏览器链；固定提交隔离写入验收→正式DB备份/保留上一版镜像→重建3000→源码/前端版本一致复核。
阶段2大部分仍待做：探索分页/主题筛选/详情、附近入口/餐饮类别、公交、收藏多选交助手、跨阶段旅程搜索/预算/住宿改名日期影响/归档恢复、主入口偏好和窄屏密度。不要把非当前ProductExperience入口旧功能当已交付。
阶段3未实施：现有Worker每6h检查7天有效旅行、打开补查、证据/版本去重、建议入口、逐旅行低风险授权、现有Revision采用及冲突安全撤销、长期偏好影响预览。不得另建写入规划链。

## Interview framing

53旧目录、15245非缓存文件恢复性核验后已删除；E:/Study仅正式源码、RoamSync-archive、RoamSync-deployment-backups。history.bundle保存旧Git refs，独有字节去重gzip及逐目录manifest。21变体纳入此归档，不整体搬回；旧分支refs仍待核验后裁减。C旧仓库其他材料不删。额外注册工作树为0。
停止agent-b测试库、关联匿名卷、3旧集成卷先备份验证tar后删除；正式roamsync_postgres_data/初始化任务/其他项目未动。当前唯一临时库roamsync-repair-test-postgres标记roamsync.temporary=product-repair，tmpfs15435，完成本地实测后docker rm -f再跑全隔离套件；全套runner finally down --rmi local。每阶段收尾临时容器/卷为0。

Windows本地uv用3.14：pytest前设WindowsSelectorEventLoopPolicy；APP_ENV=test、ROAMSYNC_LOCAL_PRODUCT=0、测试URL15435。旧demo测试需ALLOW_MAP_ESTIMATES=true，真实模型验收用false。scripts/product-repair-live.py只用隔离库并读取现有provider设置，代理host.docker.internal改127.0.0.1供本机，不打印密钥。
