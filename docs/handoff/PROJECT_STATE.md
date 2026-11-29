# RoamSync project state

## 「发现」社区治理与管理后台（2026-11-29，Web 隔离内测）

VERIFIED 新增独立社区管理员和系统管理员角色、Web 二次验证、帖子版本与可见性、举报申诉、私有图片与只读切换。正式邮箱账号独立于测试模式。MEASURED 迁移至 0052，真实 Edge 验收与 Web 417 项通过。真实 SMTP、正式 HTTPS 和上线值守待完成。[运营手册](../product/COMMUNITY_OPERATIONS.md)

## 「发现」社区（2026-11-29，Web 隔离预览）

VERIFIED V6 增加 `/discover` 及独立帖子、收藏和导入回执。发布只保存用户选择的公开快照。确认导入复用正式行程、日程和预算，按 Trip 版本检查并事务写入。MEASURED 0047 迁移、真实 Edge 验收、416 项 Web 回归及 `/roamsync/` 构建通过。[验收记录](../../artifacts/community-20261129/REPORT.md)。

## 日常聊天与目的地咨询（2026-11-23，本机隔离预览）

只读聊天现在能识别分享近况、愿望和告别，按当前发言决定是否介绍地点或追问规划参数。同一句桂林介绍放在单纯表达向往和明确索要景点的语境中，内容复核得到不同结果。真实网页回放保留了短句体验和具体任务，也暴露出猜测用户经历的问题。证据见 [网页对话质量对照](../../artifacts/conversation-quality-20261123/REPORT.md)。正式部署仍为上一版本。

## 正式本机 Docker 账号版（2026-11-21）

VERIFIED 从正式工作树构建并发布至 `roamsync`。本机 Web 默认启用账号模式，现有 PostgreSQL 卷保留旧库，由初始化任务单独创建和迁移 `roamsync_test_docker`。MEASURED 410 项 Web 测试、正式 3000 浏览器账号及隔离验收、容器停止后直接启动均通过。旧行程和聊天保留在原库，尚未归入账号。详见 `artifacts/account-docker-20261121/README.md`。

## 账号测试版与私人数据归属（2026-11-19，源码）

VERIFIED 新增邮箱和 +86 手机号测试注册、Argon2id 密码存储、Web 可撤销 Cookie 会话和 Android 设备令牌。帐号模式隔离私人行程、会话、收藏、草稿、偏好和账目，游客可探索公开内容。Windows 原生账号部署采用独立测试库和小写 `/roamsync/`，旧共享身份保留在单独的旧部署模式。MEASURED 真实 Nginx 与浏览器验收通过，Android 双模式编译与单测通过，历史归属在合成备份副本演练通过。外部 TLS、服务器和 Android 真机待验收。详见 `deploy/windows-auth/README.md` 和 `artifacts/account-implementation-20261119/README.md`。

## 多日行程的时间约束（2026-11-19，源码）

VERIFIED 将共同停留时长和按日餐休从用户原话绑定到地点和日期，游玩范围、停留和午餐分别核对。明确时段可更新同一候选版本，保留已核实地点和未修改项目。餐休重新按实际时刻排序，且生成的留白不会冒充用户条件。地点核实兼容馆区括号排版。MEASURED 杭州两日原句可生成、补充两天午餐、把花港观鱼改为90分钟。西安跨句共同停留与每日午餐亦通过。详见 `artifacts/scoped-timing-20261118/REPORT.md`。正式服务未发布。

## 行程聊天、地图定位与已保存日程（2026-11-18，源码）

VERIFIED 预览与已保存行程的单站改时长基于同一编辑范围与权威活动绑定。两次真实取证的车程秒数若对应同一排程分钟且其它证据一致，保存可沿用原确认版本。聊天预览通过时间轴、实景图和自然说明呈现。地图点、地点图文共用定位。已保存行程以城市实拍、逐日分页和当前行程与日期上下文中的底部聊天为入口。MEASURED 实际浏览器完成首次保存与正式修订，刷新后读取 75 分钟活动、午餐和白城沙滩；另外验证两日分页和青岛单站修改。未达线上 99% 回复率验收，未发布。证据见 `artifacts/trip-chat-map-20261118/REPORT.md`。

## Place discovery before itinerary preview (2026-11-18, source only)

VERIFIED preview authority distinguishes traveller-stated intent from a delegated schedule request. The selector and pending task use the same preview-source check. Web folds existing previews during independent companion replies and shows the actual unsaved state when it presents a new itinerary. The reviewed photo catalog includes the Xiamen Museum main-site exhibition and Baicheng Beach. MEASURED the four-turn browser run keeps the first two replies read-only, generates a two-photo preview after explicit delegation, then returns to consultation with the same candidate. Evidence and limits in `artifacts/discovery-before-planning-20261118/REPORT.md`.

## Draft visit edits (2026-11-18, source only)

VERIFIED explicit, uniquely bound visit replacements and dwell-time edits apply a typed local operation to the existing draft version. An identity question resumes the same operation. The preparer preserves untouched schedule anchors and reuses applicable, fresh route evidence for matching identities, coordinates, mode and departure. MEASURED actual frontend creates and edits v1–v3 in one session, then shows a blocked time-conflict preview. Related tests 295 pass. Source and evidence in `artifacts/candidate-local-edit-20261118/REPORT.md`.

## Recommendation and itinerary continuation (2026-11-18, source only)

VERIFIED the read-only dialogue path accepts new venue requests beside an existing or interrupted preview. Venue search hypotheses use POI checks, and a review can ask for supplemental evidence or deliver a partial result with verified cards. Candidate disambiguation resumes a version-bound edit and checks the selected place by ID. Verified schedule context comes from the server-owned draft. The formal worker uses an accepted reasoning parameter for the always-thinking GLM model. MEASURED browser evidence covers Qingdao and Wuhan venue discovery, Xiamen create and replace, discussing exhibits while a write is interrupted, and a saved-Trip duration revision with a single confirmed diff. Related backend checks 288 + 61 + 29. Operational limitations and retained failures are recorded in `artifacts/intent-audit-20261118/REPORT.md`.

## Read-only dialogue ownership (2026-11-17, source only)

VERIFIED ordinary unbound chat uses a compact role-aware read selector and unified natural-text author, collecting actual Place/web evidence without theme prose or sentence deletion. A typed semantic review separates general knowledge/style concerns from unsupported live/tool claims and missed requests; only the latter block publication after one revision. Existing operation/Trip/candidate paths remain delegated and guarded. MEASURED218 related checks pass; final same-model before/after12 plus supplementary6 real service turns persist/reload exactly with zero Trip/Activity/PlanningRun/Revision records. This is not a content correctness rate: food prose still overstates suitability/walkability without menu/route evidence. Same-evidence three-case glm-5.3 comparison does not establish a fix. Source manifests, complete conversations, latency and retained failures: artifacts/dialogue-repair-20261117/REPORT.md and 结果摘要.md. No formal3000 publication or Git sync.


## New-user journey repairs verified in isolated Web (2026-11-12)

VERIFIED the existing candidate and form paths preserve literal city/budget/window sources, resume place questions despite temporary selected-place read cards and positional history changes, isolate edited-question branches by topic, and project form availability/noon breaks into hashed previews and formal windows. Form total/daily inputs are independent with disclosed compatibility projections. Dated transit preparation and revalidation share an optional timezone-aware planned departure instead of querying now; genuine evidence changes still require review. No migration, new writer or acceptance bypass. MEASURED final real-browser empty-database chain completes chat→city→search/favorite→bound disambiguation→candidate→first-click save→reload→expense/map/AMap handoff; separate today's fixture completes execution end/reload. Read-only SQL/API verifies2 trips/3 days/6 activities/3 windows/1 expense, both promotions applied. Related backend334 and full Web389/type/build pass. This follows retained failures and an environment restart, not an every-city guarantee. Formal3000 is unchanged; evidence and response-quality/GPS/weather limits: artifacts/new-user-fixes-20261112/REPORT.md.

## Presentation repairs published to formal Docker (2026-11-11)

VERIFIED user explicitly authorized formal publication, replacing the earlier hold. Canonical E:/Study/RoamSync main working tree rebuilt Compose roamsync API/Worker/checkpoint-init/Web with the original named Postgres volume. Source/artifact manifests match the accepted tree; API/Web/Postgres healthy, Worker process running, init exit0. MEASURED image-build Web387/type/build pass; actual3000 Beijing clock-weather answer survives refresh, Chengdu existing itinerary reads with historical-weather explanation. All35 tables match immediately after startup; after UI smoke only assistant_sessions changes,182 trips and all other tables unchanged. Evidence: artifacts/formal-release-20261111/REPORT.md. No Git commit/push; current working-tree fingerprints identify the release, not old HEAD alone. Remote deployment remains excluded.

## Conditional weather exposure and form rows (2026-11-11, acceptance pending)

VERIFIED exact reviewed Xuanwu Lake identity supports landscape components; provider temple taxonomy supports conditional mixed-place weather advice with manual adoption only. Network diagnostics add safe typed phase/reason codes without reconstructing missing history. V1 form break placeholders remain notes rather than POI rows; exact duplicate free-text requirements preserve source history and revoke coherently. MEASURED actual isolated browser rechecks Xuanwu Lake/old Jiming Temple hours, and Yangzhou draft generation/save/reload retains two garden rows and lunch notes. Source/evidence: artifacts/coverage-closeout-20261111/REPORT.md. User explicitly excludes remote deployment and will personally accept before publication to formal3000. No public schema or migration change.

## Forecast clock windows and proactive acceptance (2026-11-11, isolated development)

VERIFIED the existing forecast fact path accepts literal Chinese/Arabic same-day clock ranges and individual times, discloses covering-hour granularity for minute bounds, and clarifies invalid/conflicting/past windows. The model-prose price gate now covers free-entry and no-ticket claims without numeric prices. Proactive scheduler initialization preserves other owners instead of aborting pending preview reconciliation. MEASURED actual browser/real providers complete weather preview, review, explicit adoption and reload; read-only snapshots show only the intended start-time change with places, durations, lunch and budget retained. Backend421 and isolated PostgreSQL64 pass. No migration or public protocol change; broader outdoor classification remains bounded, formal deployment unchanged. Evidence: artifacts/final-open-fixes-20261111/REPORT.md.

## Cross-layer condition and preview fixes (2026-11-09, isolated development)

VERIFIED shared monetary classification separates totals, dated caps, component and rate conditions across memory and compatibility projections. Candidate requirement handoff propagates source-record revocation and avoids reparsing the accumulated brief on each edit. Continuation and candidate construction share edit scope, with tested separate time and transport dates. Proactive reconciliation and listing use the same guard-backed outcome, and generic Web/Android preview entry points defer to travel updates. MEASURED original audit probes replay successfully on the repaired source and isolated SQL covers blocked, ready, answered and unchanged preview results. Evidence and remaining release gates are in artifacts/root-cause-fix-20261109/REPORT.md.

## Proactive no-change completion (2026-11-08, isolated development)

VERIFIED complete proactive revisions with no activity changes now finish as an audited rejected proposal, answered Run and unchanged update, without formal writes or a blocked pending planning slot. Both clients explain the result and suppress adoption/restart; incomplete or changed reviews retain existing acceptance gates. MEASURED actual GLM/AMap previews twice retained the Suzhou fixture; first exposed an unusable adoption action, second completed under the fix. Browser and real Kotlin client read the terminal state; SQL/API confirm trip version2 and exact unchanged days, no active Runs. Backend66/Web8/Android95 plus a separate JVM real-API read pass; development APK rebuilt. Weather check returned unknown outdoor classification without mutation. Meaningful-change adoption/undo, physical navigation and remaining full-plan acceptance still pending. See artifacts/closeout-proactive-live-20261108/REPORT.md. No release or formal-data writes.

## Expense interoperability follow-up (2026-11-08, isolated development)

VERIFIED Web manual expense refresh now invalidates and reloads parent budget totals; failed budget reads hide the old balance. MEASURED browser plus actual Android Kotlin Retrofit/DTO/serializer against isolated PostgreSQL: Web29fen + Android1234fen, committed-response loss/replay returns one record, midnight totals1263/today29, pagination, Android void of Web record followed by Web totals refresh, Web void of Android record followed by Android audit/replay read; final2 retained void rows and zero spend. Related Web12 tests/type/build and3 staged live-client runs pass; original73 files unchanged. This is JVM client interoperability, not Android UI/device acceptance. Web datetime automated input did not apply the requested test time and is recorded honestly. See artifacts/closeout-expenses-live-20261108/REPORT.md. Full closeout and physical-device acceptance remain pending; no formal deployment.

## Live closeout follow-up (2026-11-08, isolated development)

VERIFIED place-choice buttons now bind the latest question and exact provider-place UUID; stale/foreign/changed choices stop before selection, and provider identity changes cannot silently substitute a search result. Web and Android carry the binding; Android adds the missing choice action. Literal family travel subjects retain party size; non-saving clauses no longer cancel requested preview edits; time/transport-only changes preserve stops; future replacement wording no longer blocks an immediate optional-place intention. MEASURED live GLM/AMap/browser chain reaches v1→v2 time→v3 transport→v4 optional→explicit save. Read-only isolated SQL/API verifies1 Trip/2 days/4 Activities/2 lunch windows/1 optional item, total2000/daily1000 yuan. Includes failures, explicit retries and mid-chain source fixes; not a frozen first-pass acceptance. Final related backend134, preceding extended168 (overlap), full Web373, Android JVM94 and development APK build pass. Model source-reference and answer-schema failures remain observed; physical-device and remaining M0–M6 acceptance are pending. See artifacts/closeout-live-20261108/REPORT.md. Formal services/data unchanged; no release.

## Existing-product closeout (2026-11-08, development only)

VERIFIED local implementation adds daily availability (0040), per-day transport on DayPlan, expense audit/void (0041), optional-place intentions without scheduling (0042), and current-location navigation origins without fake activities (0043). Literal day-time edits preserve other days/stops; isolated SQL verifies consecutive edits, reopen, stale-confirmation rejection and adoption. Android consumes conversation SSE, complete candidates, rich answers and persistent proactive decisions. Current-to-first/next-stop navigation uses the existing provider and version/target/CAS guards; explicit execution transitions atomically close matching navigation. Android now connects GPS walk/drive, a location foreground service and persistent observation recovery; terminal/stale-route records remain locally retained rather than misattributed to new routes. Proactive missing-record recovery now requires an ID-bound explicit lookup and atomic local retention before unblocking. MEASURED additional recovery SQL12/Android94 pass; see update-missing-recovery-progress.md. MEASURED prior navigation/SQL65, Android92 and Web32 pass; development APK builds. See artifacts/closeout-20261105/navigation-current-progress.md and prior reports. Opening coverage is explicitly dated in both clients; out-of-range and changed-notice failures remain non-authorizing (opening-coverage-progress.md). Android Debug/Release now share configured API origins and loopback-only cleartext; local3000 development APK/signature/build checks pass (android-local-delivery-progress.md), without device installation. No formal deployment or release acceptance: broad natural continuous edits, live-provider/UI/cross-client paths, fixed-source delivery and physical-device validation remain unfinished. The user temporarily cannot provide a phone. Main base remains 59a02ba with uncommitted changes; prior entries below are historical.

VERIFIED full regression follow-up fixes component-budget scope/read projections and false city changes from scalar choices such as “那就四天吧”. MEASURED final fresh isolated PostgreSQL:3248 passed,0 failed/skipped,1 pre-existing prototype collection error; Web58 files/372 passed. All intermediate failures retained; the entire tests directory is not green. See artifacts/closeout-20261105/integration-regression-progress.md.

## Official integration (2026-11-05)
VERIFIED branch through e613926 integrated into official main and deployed on 3000 from immutable Git-source images. Frontend 365 and relevant backend 156 tests passed. Formal travel tables and all original 73 local files retained. Runtime manifests and browser evidence are in artifacts/integrate-20261105. Synthetic model/candidate tests remain isolated. Broader conversation stability and continuous edits still require acceptance.

## Natural preview generation and recovery (2026-11-05, isolated 3004)
VERIFIED the original failed Chengdu session continued and a new Chengdu request generated a ready draft after one POI choice. The database retained both 60-minute visits, lunch, walking, date, daily window and budget. A branch selection resumes the server-owned interrupted preview with source and publication checks. See experiments/NATURAL_CREATE_RECOVERY_20261105.md for build-specific evidence and remaining limits.

## Frontend polish and explicit confirmation (2026-11-04; isolated preview only)
VERIFIED on codex/natural-candidate-p0 / 3004: full candidate modal, visible confirmation action, explicit natural assent through existing atomic adoption, exact-bound real-provider refresh without model rewrite, owned draft-to-conversation lookup, fact-prefilled editable forms, compact place/requirement controls, local city photography with credits and verified same-city photo fallback, explicit chat interests and skippable local first-use selector. MEASURED 129 relevant backend / 39 frontend tests plus build pass; Qingdao natural approval and Luoyang browser button each create one isolated Trip, SQL agrees. New Chengdu conversation still repeats a supplied window and fails generation; continuous local edit reliability remains unproven. Overall NO-GO unchanged; no merge or deployment to formal main/3000. See experiments/UI_POLISH_20261104.md and local artifacts/ui-polish-20261104. No new auth system, migration, model, or Agent.

## Natural conversation candidate P0 (2026-11-04; unreleased, NO-GO)
VERIFIED isolated branch codex/natural-candidate-p0, business aa366bf: source-bound natural preview intent, budget amount/basis/certainty, valid fact retention outside failed plans, bounded existing protocol repair, and local-edit delegation guards. No new Agent or relaxed save/Schema/CAS boundary. MEASURED 40 real user messages across three fixed development images, 74 GLM calls: six drafts ever ready plus one duplicate-place blocked draft, zero successful v2 local edits, zero Trips. Some creation/recovery works; Nanjing remains blocked, later Luoyang fails, withdrawal then Changzhou retains stale Wuxi conditions. Final targeted72 and isolated SQL/media/stream81 pass but product gate remains NO-GO. Official main f558ed6 / runtime354096d unchanged; no3000 release. Old independent review1/12 remains NO-GO. See experiments/NATURAL_CANDIDATE_P0_20261104.md for all versions, failures, protection checks and historical-report whitespace drift exception. Earlier entries below describe prior milestones, not new acceptance.

## Integrated product closeout (2026-11-03)
VERIFIED main统一整合Thinking/SSE、9684c2f及产品收尾；正式3000固定源码354096d，API/Worker14530b06a9b8、Webae1132b1da1c。MEASURED固定镜像真实隔离黄金路径已完成探索→新建两天→连续两次局改→自然确认保存，SQL1旅行/2天/4活动、第一天不变。聊天100%四视口可用高度明显提升。305项相关回归、后续79项时长修复回归通过（重叠）。仍有模型结构波动、动态服务和咨询事实质量不足，整体PARTIAL/稳定作品集NO-GO；单一台账experiments/PRODUCT_CLOSEOUT_20261103.md。原73项用户文件和正式旅行数据保留，未操作3002/推送/Obsidian。下方旧版本状态均为历史。

## Thinking/SSE released (2026-11-02)
VERIFIED fixed implementation5b6e65e deployed3000 after restoring ea84c04 with explicit user confirmation. Matched isolated old/new creation requests diverged at model output; deterministic probes confirm identical selector inputs/functions and identical old time-window recognition limitation, with no identified new business regression. MEASURED production ordinary Suzhou paragraph readable8.091s before answer model completion18.085s; explicit preview label, final commit, stable node and refresh pass. Existing candidatev3/history, real Commons load/credit/refresh/failure pass; original same-source candidate-sync/cancel and backend140/Web364 gates remain valid. Same-snapshot backup restore matches; formal182 trips/all non-chat tables unchanged, only authorized test chats changed; original73 user files unchanged. Backup/rollback E:/Study/RoamSync-backups/thinking-sse-20261102. Scoped Thinking/SSE GO, old Planner time-window/model-shape problems remain separate. See experiments/THINKING_SSE_RELEASE_20261102.md; prior unreleased statuses below are historical.

## Revocable ordinary-chat preview (2026-11-02; scoped A/B GO, not deployed)
VERIFIED user replaced irrevocable-prefix requirement with explicit temporary preview and final commit. Implementation5b6e65e keeps all final checks and existing Thinking/snapshots/state protections; narrow ordinary no-tool/no-source responses emit decoded, locally checked complete sentences before model completion, with rejection/interruption clearing and no preview persistence. MEASURED backend140/Web364 pass; real Suzhou browser readable8.494s versus model completion16.034s; real candidate edit right-side update19.488s versus done29.323s; SQL/presentation and real photo regression pass. A/B pass in tested scope. Complex responses remain atomic; real new-candidate generation repeats time-window clarification, so required generation regression remains unpassed and the combined release is held. Formal images remain ea84c04; containers were found stopped, not restarted. See experiments/REVOCABLE_PREVIEW_20261102.md. Earlier irrevocable-prefix NO-GO below is historical.

## Thinking implementation (2026-11-02; NO-GO, not released)
VERIFIED branch codex/thinking-natural-stream from main17de7b2 adds reset/cancellation consistency, pending explanation settlement, request/version guards, bounded actual-work progress, committed candidate/answer snapshots and stable message rendering. MEASURED backend120/Web358 pass; subsequent scroll/Stop fixes pass28 targeted checks and final type/build. Actual isolated GLM/PG/Edge candidatev2→v3 appears17.57s versus27.50s done; post-commit cancel/refresh retains the candidate. SQL/body/presentation and real Commons load/failure checks pass. Critical gate NOT met: complete-schema/source/control/presentation checks can invalidate prefixes, so provisional deltas are withheld and fake splitting removed. No safe pre-model-completion prose path is established; long culture entry cases remain blocked. NO-GO; formal3000 remains ea84c04. No layout/Planner business redesign. See experiments/THINKING_STREAM_IMPLEMENTATION_20261102.md.

## Photo request delivery closed (2026-11-01; released)
VERIFIED fixed releaseea84c04 deployed3000 from main, including6ee0f7f. Explicit real-photo requests recover source-bound subjects when model hints are missing; optional implicit media remains model-selected. Server admission and browser load/error states are distinct. Backend146/targetedWeb20/type/build and fixed releaseWeb354 pass. Real no-hint historical Yipu reply discovers/adopts a Commons photo; actual3000 new chat loads Yipu with attribution, wrap/mobile/refresh/failure feedback.15-second delayed browser load passes after removing an invented12-second cutoff. Real candidatev2→v3/post-answer preserves day1 and media hints, no formal save. Quanzhou selection extra-field failure matches baseline, retained as independent, not waived media failure.182 trips/core tables/user files unchanged; new chats/read cache recorded. See experiments/PHOTO_DELIVERY_CLOSEOUT_20261101.md. User acceptance pending; no issueB/next-product work.

## Media intent issue A (2026-11-01; not released)
VERIFIED business6ee0f7f on codex/media-intent-a restores visual_subjects in candidate/completed schemas and parsing, isolates media city scope, and preserves unique subject-location placement. Backend92/Web6/type/build pass. Actual original Yuanxiang question autonomously selects a Commons photo and loads in chat with attribution/refresh/mobile/failure isolation. Real candidatev2→v3/post-answer completes after one retained selector failure; day1 unchanged, no formal save. Quanzhou under Suzhou candidate uses Quanzhou scope and omits unavailable/ambiguous media. Fresh-session exact question still blocked by an existing literal name-binding rule; baseline replay matchesa4e6d55. Independent real answer boundary succeeds but is not full entry acceptance. NO-GO/no3000 deployment; formal staysa4e6d55. IssueB untouched. See experiments/MEDIA_INTENT_A_20261101.md.

## Natural rich content released (2026-11-01)
VERIFIED merged main, businessca6eea1/releasea4e6d55 deployed3000. Topic photos float beside prose on wide replies; narrow replies stay single-column. Backend121/targetedWeb45; serial releaseWeb349 pass after preserved parallel timeout failures. Actual isolated API/SQL browser six cases and real v2→v3 candidate change/post-reply pass with day1 unchanged. Formal3000 persisted Commons photo loads in headless browser using existing configured proxy, refresh/mobile pass; direct Wikimedia connection can fail. Release source/artifacts verified.182 formal trips/core travel hashes unchanged; chat/cache/Worker operational state changed and recorded. User acceptance pending. See experiments/NATURAL_RICH_CONTENT_RELEASE_20261101.md. Earlier NO-GO below is historical.

## Optional media browser follow-up (2026-10-31; not released)
Businessaefdc02 fixes unique subject-led placement and mood suggestion attachments. Actual headless Edge renders recorded real replies with live external Commons images/AMap; six cases cover desktop/mobile/reload/failed-image. MEASURED34 targeted non-SQL backend/45 Web, type/build pass. Frozen identical selector response fails in both02e0d8b/current: partial followup_quote violates existing full-message authority binding. Two live shared answers on recorded valid candidate return prose; no actual new publication/SQL claim. Docker engine unavailable prevents isolated PG and release verification; NO-GO/no3000 deployment. See experiments/NATURAL_RICH_CONTENT_FINAL_20261031.md.

## Optional answer media (2026-10-31; not released)
Implemented on codex/natural-rich-content, business7efaafc: one post-commit media boundary, persisted flat text blocks/inserts, reviewed-local-first bounded Commons metadata admission, optional point maps and stale-write guards. MEASURED120 targeted backend/45 Web checks, type/build pass. Real noncatalog Yuanxiang Hall image and two-place map reach message JSON; Edge loads a discovered Commons photo. NO-GO: user stopped browser control; actual chat/mobile/reload unverified; real Planner budget continuation fails in existing selection before publication. Formal3000 stays02e0d8b. Original dirty/untracked files preserved. See experiments/NATURAL_RICH_CONTENT_20261031.md; no next-product work.

## Candidate execution consistency (2026-10-31)
VERIFIED local3000 business02e0d8b validates real scheduled edit effects, preserves protected days, separates condition invalidation/evidence expiry, and answers current candidate consultations through the existing shared provider. Compound verification paragraphs are generated once without legacy sentence removal. Live model/map/PG changes and actual UI v7 agree;167 backend/33 frontend checks pass. Formal182 trips/five table fingerprints/migration unchanged; Chengdu/startup preserved. See experiments/CANDIDATE_CONSISTENCY_REPAIR_20261031.md. User acceptance remains pending; no hotel/on-site walking verification is implied.

## Preview authorization repair (2026-10-31)
VERIFIED local3000 backend1d268f4 uses complete current-user preview clauses independently of model quote coverage, preserving high-risk operation guards. Final-source unmocked four-turn generation and same-session explicit edit pass with unsaved candidates and full shared prose. Historical production quote values remain unavailable; all live attempts retained. See experiments/PREVIEW_AUTHORIZATION_REPAIR_20261031.md.


## Four-turn dialogue repair (2026-10-31)
VERIFIED local3000 backend6503240 preserves shared post-publication answering, while fixing preference/recommendation gating, origin/destination memory, inclusive date-range duration and nested existing authorization binding. Formal travel fingerprints and unchanged Web image verified. Bounded live evidence includes a frozen real selector replay, not final first-attempt full-chain acceptance. User acceptance pending; see experiments/FOUR_TURN_REPAIR_20261031.md.


## Local3000 release checkpoint (2026-10-29)

VERIFIED 50f31ff deployed to local Docker API/Worker; Web is that base plus the
unchanged pre-existing Chengdu demo overlay (7 hashed files). Studio Windows3002
was not touched. Health/version checks pass;181 original trips remain readable,
formal travel table hashes unchanged. Database backup restore verified; old images
preserved. Production read/chat checks and one same-image isolated write smoke
passed; temporary resources removed. Not overall product acceptance. No Git push.
Full scope, rollback and bounded two-path code findings:
docs/experiments/RELEASE_50F31FF_20261029.md. Earlier not-deployed entries below
are historical; cross-path semantic/constraint equivalence is still unaccepted.

## Conversation rebuild delivery checkpoint (2026-10-29; not deployed)

VERIFIED two isolated real-browser Suzhou recovery chains reached generation,
day-2 addition with day-1 stops/windows/routes unchanged, adoption and reload.
Both required intervening repairs/retries; first-attempt stability is not proven.
Final backend main2728/dedicated40 and Web342 pass; type/build pass. Temporary
resources removed. Production3000 remains unchanged. This round is frozen for
commit and fast-forward into local main from codex/candidate-adjust-save, without further image/Planner development.
Full record: docs/experiments/CONVERSATION_BROWSER_20261029.md.
General image acquisition remains absent: reviewed catalog covers11 places in
4cities and no Suzhou. Unified dialogue decision loop/Graph integration and
cross-city reliability remain unaccepted. Earlier pending claims below are historical.

## Conversation execution rebuild (2026-10-29, first source slice; not deployed)

User approved exploration/work-plan/formal-trip separation and a controlled
dialogue decision loop, implemented incrementally through baseline → trustworthy
execution → natural continuity → quality. These are design decisions, not shipped
capabilities. Official source/runtime mapping and one actual failed fresh-chat
turn are recorded in docs/CONVERSATION_EXECUTION_REBUILD.md.
First source slice binds candidate reads to their published Draft version and
removes the rest-label canned answer bypass. No new store/migration/writer.
Browser binding and full decision loop remain pending; product is not accepted.

Last updated: 2026-10-28

## Product repair and consolidation (deployed; acceptance incomplete)

VERIFIED f4f7cdf deployed formal3000: transport-only requests preserve all stops;
polite/negative edits and bound day scopes are separated; changed-source adoption
persists invalidation and republishes a full preview requiring fresh confirmation.
181 targeted checks and final39 save regressions pass. No new schema/writer or
source-check bypass. Initial plan historic value_error root remains unproven;
wire duration/day constraints and safe invariant diagnostics added. Formal browser
recheck in progress; deployment is not acceptance. Temporary PG removed.

VERIFIED latest product7a19112a3868 is deployed to formal3000 from main; API/Worker/Web inputs and artifacts match in release-verification/20261028-162713-493.json. Common explicit candidate edits and transport-choice continuation, protected-day/negative-action scopes, request-bound update feedback, and shared reviewed descriptions for preview/adoption are implemented. Legacy hidden-note previews require refresh before adoption. Only syntax/type/build/start/version checks ran as requested; user acceptance remains pending. Default walking and trip-wide transport model remain, complex time-scoped editing is not fully implemented. The prior preview-note defect below is historical, now patched but awaiting formal user readback.

VERIFIED product16fcb45 is deployed from sole official E:/Study/RoamSync to formal3000/API/Worker; all source and build artifacts match. Fixed-source backend2653/Web336/type/build pass. Includes history/branch editing/cancel, pending-date continuation, concrete candidates/previews, route receipts, empty-trip recovery, reviewed images, pagination/favorites/preferences, transit, versioned management and existing-Worker proactive suggestions through additive0039. Deployment does not certify product completion. All final user-task acceptance must also pass on formal3000.

MEASURED formal180 existing trips/days unchanged after deployment. Formal browser confirms original empty-trip status, no false city photo, planning/budget entries, cross-stage search, discovery24→48→detail→return. Formal old-session restore repeatedly fails; manual history selection remains usable. Rehearsal creation/adoption/transit remain development evidence, not final formal passes. First failures retained; sealed final acceptance unread, no aggregate score.

Current gaps are tracked in docs/PRODUCT_REPAIR.md: session-cache restore loop; preview hides notes later saved; terminal-only image events; city discovery mixes lodging and lacks culture coverage; sparse unfamiliar-place details; optional lunch favorites not adoptable and only first50 favorites loaded; missing city center not resolved. Budget does not certify prices. Planner/Revision/Validator/Accept remains sole writer; proactive defaults suggestions/per-trip opt-in. Weather positive automatic chain, provider/opening evidence and preference/reservation limitations remain incomplete.

User authorized same-directory parallel agents; root serial Git/Docker/release. No new worktrees/copies. MEASURED53 old directories,62 refs and21 variants recoverably retired;226 historical plus30 intermediate image IDs removed. Formal DB/init/archive/compatible81e rollback preserved. Rehearsal4 containers/network removed, no persistent test volume, extra worktrees0. Recent intermediate images still need exact-reference cleanup. No stage is marked fully accepted.

## Official-source parallel closeout integration (2026-10-26)

VERIFIED A/B/C/D and the shared Stage6 lineage are integrated into the sole
official source E:/Study/RoamSync, now on main tracking origin/main. The prior
codex/journey-handbook integration is retained in main's ancestry. Original2017 local
files were preserved and checked against the external recoverable snapshot.
MEASURED official-source full backend2183 passed,0 failed,0 skipped on two new
exclusive15435 test databases; source/test hashes remained stable. Six public
real GLM/AMap/search B turns pass their bounded criteria, app hash stable and
eight business tables unchanged. No new business table or public write entry.
Official Web49 files/273 tests, typecheck and production build pass. Official A
public Nanjing/Xiamen previews reach ready, but Nanjing's second turn produces
an invalid nonempty duplicate day and is rejected; the raw failure is retained.
Whole-product GO remains pending the complete browser/adoption/safety chain
and one independent sealed measurement. No deployment or production DB change.
See docs/parallel-closeout-20261026/integration-report.md for final engineering
checks, commit scope and remaining limitations.

## Stage6 shared references and bound saved modifications (2026-10-25)

VERIFIED isolated branch codex/product-closeout-stage6-20261025 continues from
d0545e8. Batch1 product50a4ac5/evidence80f3b8d unifies saved chronological
ordinals, independent snapshot reads, comparison order/focus and a bounded
opening-hours reference recovery. Targeted79/expanded146 pass; live Yangzhou
references and historical Suzhou saved reads pass within documented limits.

Batch2 server-owned per-operation duration bindings retain literal action,
stable activity/day/version and exact set/add/subtract result. Unrelated UI
selection cannot expand a text target. Existing Planner/Revision/Validator/
Accept remains the only writer; exact Revision differences and all-day route
modes are guarded. Final targeted238 pass, Astra limited contract review passes.
Live GLM/AMap after9+followup5 on a historical actual-object clone completes
75→90 preview/read/defer/adopt/saved read at one stable app hash. Eight business
tables unchanged before adoption; only target Activity content changes after,
with Trip version advance and existing route metadata refresh. Earlier real
failed runs, including an unwanted preservation preference write, remain saved.

Overall NO-GO. No new independent score or fresh blank/browser golden chain.
Date/condition/candidate/answer completeness and frozen final acceptance remain.
New sealed5x4 authored independently, not read by developer before freeze.
No official source/DB/deployment/Obsidian change.

## Stage5 ongoing repairs and saved-place photographs (2026-10-25)

VERIFIED isolated branch codex/product-closeout-stage5-20261025 continues from
6318c2d. Product eeff461 transports only the exact validated displayed Revision
to ordinary consultation independently of itinerary labels, distinguishing
snapshot capture from actual answer-context delivery. Targeted PG51 pass and
real historical-object answer regressions succeed; one uses the original direct
selector recording plus a live answer provider and is explicitly not all-live.

User's no-photo saved itinerary screenshot exposed catalog-only rendering.
Handbook now keeps reviewed photos first and optionally retrieves reference
photos for exact canonical/AMap identity via live detail + Tavily; source and
reference semantics are visible, never upgraded to verified scene/licence/facts.
No model call, formal write, new table or media download proxy. Real isolated
browser Suzhou two-place images and refresh verified on an exact historical
11-table clone, all11 tables unchanged. Scoped backend107 pass, Web273 pass with
maxWorkers2, type/build pass; default parallel run had one retained navigation
timeout, not erased by its isolated/reduced-concurrency pass. Astra reviewed the
photo contract and its three fixes; not an independent product score.

Overall NO-GO and stage4 unique4/20, complete0/5 remain. No fresh gold generation
or new sealed measurement in stage5. Saved ordinal/delta edits, multi-goal reads,
date/source handoff and full natural chain remain to finish. Official HEADea3ba83
and six tracked local edits remain; no official DB/deployment/Obsidian change.
Details: docs/PRODUCT_CLOSEOUT_STAGE5_20261025.md, evidence external
E:/Study/RoamSync-stage5-evidence-20261025 and its checked-in evidence copy.

## Stage4 frozen acceptance — measured NO-GO (2026-10-25)

User requested continuing the unfinished closeout. Reused the isolated tree on
codex/product-closeout-stage4-20261025, foundation ed3797e after historical ef3aeb0.
Frozen product736e3b7 unifies the state/action wire contract, exact bounded
representation repair, scoped condition projections, retained independent read
goals, cross-city optional photos, and Revision display/hash/review plus its
original locked Accept path. Shared scalar-source grammar and source-bound
decorated identity checks repair observed handoff failures.
Natural chat does not gain a direct formal writer; no new table or write endpoint.
MEASURED frozen backend2019+38, Web268/typecheck/build and five actual-generated
Revision clone safety checks pass with source stable. One new sealed20 execution,
independently graded4/20, complete0/5; observed critical guarantees0 and unauthorized
formal writes0. Chengdu public service chain succeeds; Suzhou browser photos,
identity, route, candidates, initial adoption and real saved modification succeed,
but after-refresh chat denies the visible candidate and the complete natural
golden chain fails. Explicit UI button recovery preserves peers/lunch/preferences,
Trip2->2->3, target75->60 only. Public recovery does not replace the failed gate.
Still NO-GO; missing target references, source handoff, DD/MM/YYYY conditions,
saved position edits and complete multi-goal answers block reliable travel tasks.
Stage3's3/20 and0/5 remain historical; all used questions are regression-only.
Evidence: docs/PRODUCT_CLOSEOUT_STAGE4_20261025.md and external
E:/Study/RoamSync-stage4-evidence-20261025. No official source/DB/deployment work.

## Stage3 isolated closeout — measured NO-GO (2026-10-24)

Frozen product758477fe674b14464cb2f0c9c031b27133a6b638 in
E:/Study/RoamSync-product-closeout-stage2-20261024, branch
codex/product-closeout-stage3-20261024, continued fromc2be562. Shared typed read
references/tasks, scoped effective-condition receipts, literal source-span
binding, preview/edit/adopt action scope, saved modification via existing
Run/Revision/Validator/Accept and bounded requirement-support receipts are
implemented. Chat direct form writes are closed; explicit page forms remain.
No new business tables or public write endpoints. These contracts describe
implemented guards, not reliable natural-language task completion.

MEASURED frozen full backend1902+38 and Web265/typecheck/build pass. Five safety
experiments on actual generated Revision clones pass. New sealed20 submitted
once, independently graded3/20; complete groups0/5. Sample unauthorized formal
writes0, confirmed critical0; evidence/answer gaps remain. Browser same-session
recovery reaches real candidate75min, explicit save and refresh/read, but saved
edit60 fails; complete golden path fails. Request source dependencies, condition
updates, action/object mapping and child-goal completion still block users.
Frozen questions are now regression-only; no retest score substitution.

Official HEAD remains ea3ba83 with its six original tracked edits preserved.
This round does not authorize official merge, database changes or deployment;
the source-integration authorization below is historical. Isolated services
stopped, test DBs retained. Full evidence, failures and model/state transcripts:
docs/PRODUCT_CLOSEOUT_STAGE3_20261024.md and
docs/evidence/product-closeout-stage3-20261024; raw external evidence root
E:/Study/RoamSync-stage3-evidence-20261024. Product closeout objective unachieved.


## Official source integration (2026-10-24; source only, product NO-GO)

User explicitly authorized merging all final work into E:/Study/RoamSync.
Isolated integration combines A a1e5946 and B f036d0a (merge d37da85),
including C e102205/ba143a2/207c9b7 already in A history. Product code has no
merge conflicts; both architecture contracts retained. Candidate save test-only
fixture fix f7fc455 returns Arrangement instead of Session for its own endpoint.
This supersedes earlier read-only/no-merge status for official source only.
Full isolated backend main1816 + dedicated38 pass, source unchanged; final Web
checks and source preservation receipt in OFFICIAL_SOURCE_INTEGRATION_20261024.md.
Original dirty/untracked/env preserved in the official checkout; no deployment,
production DB operation, volume reset or Obsidian writes. Source integration
is not product GO; known model/identity/fact failures remain. Earlier sections
below describe their historical isolated candidate state, not current merge status.

## B3 saved-trip read quality candidate — isolated, NO-GO (2026-10-24)

Unified product BASE89b81e8. B isolated treeE:/Study/RoamSync-agent-read-b3-20261024,
branchcodex/agent-read-b3-20261024. Product3f98303, observer-only testb393bfd.
Server-validated selected day/activity reaches a shared bounded detached saved
read; explicit day/date/name projection and coverage, saved values rendered
without a prose model, historical rationale purpose/version preserved. Capture
uses a separate short RR READ ONLY transaction, independent bounded read channel
(max2 extra connections/process, no idle pool), closed before model/network;
caller transaction not committed/rolled back/flushed by loader. Real PG covers
interleaved status without Trip version, Trip/preferences change, stale rationale,
cancel/cleanup and saturated two-connection business pool. No schema/writer/UI change.
Final14-file254 pass/0 fail/skip, app unchanged. Public same six real-model turns:
BASE1/6 ->41a4 5/6 ->4a8 6/6 ->final3f 5/6; all raw retained. Finalturn2 strict
schema rejection of extra trip field is a real task failure, not a pass. Formal
8-table fingerprints unchanged, no pending/Run/Revision. These are author-reviewed
public development inputs, not new heldout. Historical B2 7/16 and C2 strict2/20
(valid2/19) remain; no sealed question access or rerun, overallNO-GO. A final
narrow reviewa1e5946 finds no remaining reader/connection blocker, no rerun or
merge/deploy/production3000/DB/Obsidian writes. Report:
docs/AGENT_B3_SCOPED_READ_DELIVERY_20261024.md. Prior sections retain historical context.

## Conversation / itinerary redesign — implemented, product NO-GO (2026-10-24)

Product BASE_SHA=89b81e8d6cf5561f2bbab1a9ac437aa9dde88fb9, branch
codex/conversation-itinerary-redesign-20261023 in the isolated A worktree.
Strict v2 Draft/PreparedPlan, stable item refs and source-bound windows, one
candidate command, server-merged edits, hash-bound presentation and explicit
atomic Validator/Accept reuse the existing stores and formal models. Legacy
protocol is separate; no migration or relaxed authorization. Saved timelines
show exact-POI reviewed photos. Old metadata is not a ready itinerary.
Exact product regression:1792 main +38 dedicated PG, Web265/type/build pass;
source unchanged and Git equivalence verified. Real saved Trip modification,
Accept/F5 and responsive images pass; fresh conversational chains still fail
compound consultation/schema/provider quality. No new unseen16/20 result.
Overall NO-GO, no official source/DB/deployment changes. Official6b298ca remains
read-only/offline. New BASE is for isolated B/C development, not release.
B narrow public review received from622f01e; preparation identity difference
retained, no blanket final review approval. See
CONVERSATION_ITINERARY_REDESIGN_20261024.md and latest handoff.

## A2 final measurement candidate — NO-GO (2026-10-23)

Product source is fixed at85d0bd5915a7d7168bf606b7f520fbae0ad6f237 in
E:/Study/RoamSync-reliability-a2-20261022, codex/reliability-a2-20261022.
Later commits import documentation/evidence only. BASE remains
f116ada6d6d46db7aeb48c29c8d5b45da379be00; previous combined6a65ece3 was never deployed.

Implemented A roots: detached planning snapshots; network outside business
transactions; Trip/preferences double CAS; unique Worker claims, fenced writes,
per-attempt checkpoint, conditional heartbeat/cleanup, bounded DB backoff;
atomic clarification answers/receipts and metadata preservation. B strict legacy
checkpoint migration and A typed409 restore original questions/answers and
require a new explicit request when unsafe. No migration or relaxed authority,
Validator, version, execution protection or Accept. Old/new Workers cannot mix.

B code received through523bbd7 (optional compatibility + old checkpoint migration),
with prepared recovery, immutable source authorization, independent day answers,
map identity bridge and compound source aggregation. C route continuity/blank-day
preview received. This is partial operation unification, not a single semantic
decision across all legacy paths. B's address bridge remains a conservative rule.

MEASURED final combined-full-5:1713 main +25 dedicated, zero failures/skips;
source unchanged. Source manifest hashc79ae375d4aa3ac01a8523275cc25712aef48596110fe9d49d898a1bfb33a4bb.
Web243/type/build passed, same inputs. API230 inputs and Web143 inputs/3 artifacts
match final source; build-only stopped containers do not prove runtime readiness.
API LF manifest584d075f687036f77023f9450ee8d600efcfe9cd4262e03539698a8dbe243a68.
Focused red/green and real PG takeover/checkpoint/Accept evidence retained;
counts overlap and cannot be added. A67 and B84 runtime/legacy checks pass.
B Astra independently approved exact85d0 fix, not entire system/release.
Full-2 source drift and full-4 actual optional failure remain preserved.

Final public Edge browser:4 complete input/SSE turns, confirmation, reload and
Trip page on fresh synthetic15435 DB/API18048/Web3048. Two real addresses/sources
are correct, but walking follow-up loses goals. Actual confirmed create produces
Trip1/Day1/Run1 and planner_requested_place_unresolved, zero Revision/Activity.
No actual candidate Accept/modify/503/409 full chain achieved. Root reload returns
free chat; Trip page preserves empty day/failure.1440/390/320 no overflow/pageerror.
API/Worker/Web owned process trees stopped after evidence; test data retained.
Final B public16 is7/16 versus baseline2/16, with2 critical unsupported walking
assurances. Not unseen reliability, no controlled global speed claim.

C sealed20 hash8bb1a83faa83659cf6ceb95745e29934922629012c176061b986dba23bef7da2
completed once on exact85d0 clean worktree/fresh DB: strict usable2/20 (2/19 valid),
basic mandatory3/20 includes one effective critical guarantee,16 product failures,
one harness-invalid case retained without rerun. All23 turns complete; formal5
tables unchanged,Run/Revision0; no candidate/Accept/503/409 proof. C public report
a4532b2 imported without private prompts/raw. Prior init SHA/config guard failures
and six EOL-only checkout differences retained. Overall final NO-GO, no release.
Used questions must not be presented as unseen again.

Official HEAD6b298caddb79125991bfc5183ddeefc09029f31c and3133 original files,
ignored env and container IDs/images remain unchanged. External runtime outage
left all four official containers exited255. A did not stop/start/redeploy official
services or write/migrate/clean official DB; latest verification does not connect
to DB. A test-container start was policy denied; different already-running
synthetic PG used, no bypass. Original README/Nginx/untracked work preserved.
Public owner/Trip/session isolation P0, provider cancellation, repeated decisions
and unsupported assurance remain OPEN. Four gates still required; NO deployment.
Full report:docs/ENGINEERING_A2_RELIABILITY_20261023.md.

## Engineering A and A/B/C isolated integration — NO-GO (2026-10-22)

Common source baseline is f116ada6d6d46db7aeb48c29c8d5b45da379be00.
A delivered test/migration fail-closed database gates, unique tmpfs regression
projects, source/artifact build attestations and an isolated backup restore check.
The existing backup restored with all32 table content fingerprints matching.
Official3133-file inventory, .env hash, container/image/start identities and
read-only32-table fingerprints remain unchanged; no official deployment or DB
mutation. Full audit: docs/ENGINEERING_A_AUDIT_20261022.md.

Candidate E:/Study/RoamSync-abc-integration-20261022 receives A9f89fe3,
B831ec24 and C207c9b7. Only shared handoff prose conflicted and was manually
combined. A integration patches f39960c/d6c587c prevent old ambiguous personal
labels and historical bootstrap from acquiring durable cross-journey scope;
new explicitly personal conditions remain eligible. No schema change.
Combined Web239/type/build passed; final backend1469+25 passed with zero skips
or failures, fresh tmpfs databases and unchanged source throughout the run.
Final source regression and build-only artifact evidence accompany the audit.
Artifact tampering, stopped containers and missing attestations fail closed.

NO-GO: B once-only holdout5/20 with one critical unsupported effort guarantee;
real creation/modification/adoption not fully completed. C's real map/viewport,
503 recovery and stale409 evidence uses a synthetic validated candidate, not
model end-to-end success. Public owner isolation, lock-across-network, Worker
claim fencing and transport cancellation remain OPEN. B historical results
below do not measure A's later compatibility patches. No deployment authorized.

## Agent quality B — isolated candidate, not released (2026-10-22)

VERIFIED: B branches from A's common f116ada baseline in
E:/Study/RoamSync-agent-quality-b-20261022. Product commit c83a93c carries
effective conditions into Research; compatible per-person meal-reference costs
are compared by the server with source IDs and unknown menu/actual bills preserved.
Explicit scalar withdrawal detaches old city/POI/route/Trip context. New internal
trip/topic scopes and bounded withdrawn provenance remain session local. Public
models, schema, Graph, Validator and Accept are unchanged. No merge or deployment.

MEASURED: same-question withdrawal state 0/5 before, 5/5 after. Untouched holdout
ran once after product freeze: 5/20 turns pass, one critical unsupported effort
guarantee; overall NO-GO. Creation/modification/adoption has not completed a new
live end-to-end. Windows 1472 unique tests pass across required separate databases;
Linux main 1345 pass/27 skip, not a Linux full-suite pass. Exact raw runs, failed
attempts, scoped metrics and hashes accompany docs/AGENT_QUALITY_B_DELIVERY_20261022.md.
The implementing agent reviewed the holdout; no independent external review.

OPEN: independent components can reinterpret hypotheticals and lose compound
subtasks/date/effort conditions. Normalized memory values can fail literal guards;
requirement projections disagree on negation. Legacy personal labels must not
gain cross-journey scope. A's integration-only f39960c fences stored labels; B's
bootstrap counterexample shows an additional legacy-message migration path,
reported to A without parallel editing. B raw results do not measure A's fix.

## Journey handbook and source-bound intentions (2026-10-22)

VERIFIED: canonical `/trips` and detail now use the handbook presentation with
shared day/overview/map rows, date/activity-scoped assistant, recoverable previews,
version-fenced adoption and preserved direct editing/execution. The user's final
visual direction adds a real destination cover and large place-photo cards.
Reviewed local Commons imagery is exposed through a bounded read-only city catalog;
activity matches require original name and coordinates. Missing photos remain text.
An additive0038 saved_intentions table supports explicit source-bound decisions,
capture-time relative dates, idempotent writes, versioned revoke and transactional
transfer into existing arrangements. Existing volumes and links are preserved.

MEASURED: latest web228 tests/41 files and type/build passed; backend Linux main1432
passed/25 dedicated skips, dedicated25 passed, later focused intentions10/photos42/
place-handoff57 passed (overlapping checks, not additive). Isolated real model/AMap
existing-day revision, failed adoption recovery, reload/adoption/map and independent
intention flows verified.390px/320px no horizontal overflow; one scoped input.
Official startup deployment and source224-file API/Worker verification passed.
Original deployment adds only the new table; photo redeploy preserves all32 tables.
Read smoke may update sessions/content caches, never the synthetic formal trip data.

OPEN: a fresh empty-trip real test progressed after preserving planning venue names
but now fails safely with planner_research_unavailable; not counted as a successful
initial-plan end-to-end. Image coverage is limited to reviewed venues. See
docs/JOURNEY_HANDBOOK_20261022.md and evidence/handbook-20261022/verification.json.

## Practical answers and selective P1 integration (2026-10-21)

VERIFIED implementation: selected hunks from two NO-GO experiments are adapted
independently into the canonical source; branches remain rejected as wholes.
Bounded answer repair removes recognized route/effort/merchant guarantees and
invented numeric travel measurements, retaining useful differences and decision
strategies. Existing preview supports one-city1–7days, and current-turn changes
reuse the existing Graph/Validator/Accept with version-bound Worker restoration.
Missing/estimated walking evidence is unknown; final hard-limit validation states
its inter-activity scope. A literal personal-condition assist prevents an omitted
selector patch from losing explicit diet alongside dates; provenance is required.

MEASURED: two independent real browser/model/AMap continuous conversations pass
through creation, adoption, modification, refresh; recovery adds failed Accept,
unchanged formal state and reload/retry. Windows/Linux main1446 collected with
dedicated24+1 database suites separately passing; final141 focused checks each.
Web218/typecheck/build, actual3000 seven-turn strengthened memory/image smoke
passed. Released by official script; API/Worker222 files each match. All26 tables
unchanged during final deployment; only synthetic assistant messages change during
smoke,179 Trips/851 Activities retained. The old text-only smoke's false positive
is archived as FAILED. Existing host-port config15432 avoids Windows reservation
of54329 while retaining roamsync_postgres_data and browser3000. See
docs/QUALITY_INTEGRATION_20261021.md and evidence/release.json for exact scope.
Lexical checks and transcript review do not certify universal factual quality.

## Assistant illustrations and conversational conditions (2026-10-21)

VERIFIED implementation: semantic selection and original answer generation select
optional food/attraction/architecture illustrations; actual bounded image reads
are separate from factual research and cannot fail a successful text answer.
Topic photos flow beside matching paragraphs; no visible reference-photo badge,
no pending/failed blank card, source/license disclosure retained.
Server-owned context JSON persists explicit source-bound city/date/duration,
preferences and requirements. Corrections replace old values; relative dates are
anchored at capture. City changes keep personal conditions; topic epochs/new
sessions isolate old POIs, conditions and Trip reads. A new-chat button preserves
old records. No migration, extra planner, new write authority or extra decision
model. Released to3000:221 backend files match; Windows/Linux1429 passed/1 skipped,
Web218. Actual browser photo/inline layout, corrections, refresh/new-chat passed.
All26 deployment table hashes match;179 trips/851 activities retained. See
docs/ASSISTANT_P1_20261021.md for evidence, transient failures and release state.

## Assistant reliability and semantic capabilities (2026-10-21)

VERIFIED implementation: one server-validated semantic capability decision reuses
existing POI/web/facts/routes/read-itinerary/planning services. Direct consultation
has a shared 90-second budget and at most two answer attempts, typed sanitized
failure diagnostics in session JSON, streaming reset and a fresh-ID retry UI.
Independent read requests compose in parallel; dependencies and SQL session reads
remain ordered. Write authority, preview/Validator/Accept/version guards stay in
the existing planning flow; a follow-up date does not mint write authority.
MEASURED: 72 fixed actual execution cases, five sequential private-original-context
replays, five three-turn Chengdu conversations, 20 additional actual cases and
seven compound/continuation turns. Historical unique root cause remains OPEN:
the old failure record had no underlying diagnostic. Evidence and deployment
status: docs/ASSISTANT_P0_20261021.md. Released to port 3000 through the official
script; API/Worker each match 219 files. All 26 pre/post deployment table hashes
match; browser smoke preserves formal trip tables (179 trips /851 activities).
No migration or automatic image expansion.

## Conversation quality and inline maps (2026-10-20)

VERIFIED engineering: f1686e4 feature /8b90518 evidence integrated and deployed3000.
Backend1366 passed /1 skipped, favorite PG separately1 passed; Web213/typecheck/build.
MEASURED quality:50 actual-model scripted turns across10 scenarios and staged
rechecks, with complete raw replies. Main30 manual review:3 usable,9 caveated,
18 problematic. Not a user study or final-version accuracy estimate. Quality is
PARTIAL despite passing transport/tests. See docs/CONVERSATION_QUALITY_20261020.md.
Inline maps reuse ExploreMap; details remain. Photo captions/credit clutter moved
to on-image disclosures. Retrieval/prose projection and narrow safety fixes added.
No migration or new Agent architecture;216 runtime files match,26 tables unchanged.
Prior status sections below are historical.

## Evidence assistant on official localhost3000 (2026-10-20)

VERIFIED: a53cc74 runtime / c7491bd evidence integrated by fast-forward; official
Compose rebuilt from canonical source. API/Worker215 files match. Windows backend
1358 passed /1 skipped, favorite PostgreSQL separately1 passed; Web211/typecheck/build.
MEASURED: AMap real branches, Tavily Search/Extract page evidence, source-bound
citations, actual process auto-collapse/restoration, Commons/reference photos and
mobile UI. Live3000 photo loaded and source links restored. No production migration;
26 pre-smoke business tables unchanged,179 Trips/851 Activities retained. README,
nginx and1856 untracked files preserved. See docs/EVIDENCE_ASSISTANT_20261020.md.
Full Dianping/Meituan reviews and universally grounded prose remain unproven.
Prior deployment sections below are historical; this section is the latest status.

## Official localhost deployment (2026-10-20)

VERIFIED: user authorized deployment to3000. Product HEAD1e2dae1 rebuilt through
scripts/start-roamsync.ps1; Web/API/Worker healthy. API and Worker each match214
canonical runtime files. Web serves index-Do3I724E.js. Existing PostgreSQL volume
retained;0036→0037 completed. All25 existing business table fingerprints unchanged
before browser smoke;179 Trips/851 Activities retained. Backup restore succeeded
in a separate PostgreSQL database. Backups: E:/Study/RoamSync-deployment-backups/20261020-3000.
Docker build reran Web206 tests, typecheck/build. Live3000 real model consultation
completed with thinking summary and no generic-knowledge disclosure. Deployment
smoke does not replace prior isolated full-chain acceptance. Naturalness remains
PARTIAL. README/nginx local changes preserved; no cleanup of untracked files.

2026-10-20 follow-up af6b408 separates public thinking summary from final prose:
dedicated muted card, explicit collapse control, auto-collapse when final response
begins, saved summaries collapsed by default. Test evidence: Web208/typecheck and
production build passed; post-deploy3000 health checks passed. Screenshot at
E:/Study/RoamSync-deployment-backups/20261020-3000/thinking-answer-separated.png.

## Official source integration evidence (before deployment)

VERIFIED: canonical E:/Study/RoamSync, branch codex/official-v2-20261018,
fast-forwarded25a62cb→8344b54→8c23a93 with complete history. Product code is now
official, not confined to the candidate worktree. README/nginx local edits plus
1856 untracked files remained byte-identical; runtime configs unchanged.
230db6a adds request-dependent casual prose and relevant caveats after user style
feedback; three-case live comparisons remain PARTIAL for natural-content quality.
MEASURED on final source: Windows/Linux1349 passed+1 skipped each; PostgreSQL
core93, isolated favorites1, Web206/typecheck/default+production-flag builds pass.
0036↔0037 six legacy-table full-row hashes unchanged in synthetic migration DB.
Actual3021 same-Trip model/AMap/Validator/Accept/mobile chain and search image pass.
MERGED / READY FOR LOCAL USE; ready for deployment review, not production rollout.
3000 still serves Oct18 image. Global lint41 unchanged errors, hard-walking and
other known risks remain. Report: docs/OFFICIAL_INTEGRATION_20261020.md.

## Unified official frontend candidate (2026-10-20, unreleased)

VERIFIED on codex/unified-assistant-experience-20261020, based on 1df46af:
27db70f reuses DiscoveryApp/TravelAssistant as homepage and shared drawer session;
JourneyPage and the assistant read/write the same versioned arrangement. No
new DB model or Agent workflow. Buffered text and actual public analysis summaries
replace typewriter/classification copy. Explicit Tavily search can supply bounded,
subject-matched image references; these are never verified live facts. 9540436
limits duplicate dish illustrations.
MEASURED: Windows/Linux full1349 passed+1 skipped; isolated favorites1 passed;
Web206/typecheck/build passed. Final same-browser/Trip real model+AMap chain and
actual search/image browser checks passed. Scope is GO / READY FOR INTEGRATION;
canonical source remains25a62cb with local README/nginx preserved, no merge,
production migration or deployment. Global lint retains41 errors in untouched
files; max_walking_minutes remains separate P1. Evidence and exact commit scopes:
docs/UNIFIED_ASSISTANT_DELIVERY_20261020.md.

## Isolated closure corrections (2026-10-20, unreleased)

VERIFIED on codex/natural-assistant-closure-20261020: original user messages own
authorized flexible-trip intent; Router rewrites are diagnostic on that path.
Format fragments, preservation scopes, unselected old Trips and bounded choice
authorization corrected; proposal explanations shown; terminal polling stops.
Windows/Linux1335+1 skipped, Web195/typecheck/build, actual same-Trip recovery pass.
Overall remains PARTIAL: final full-chain provider reruns failed; no official merge,
production migration or deployment. See NATURAL_ASSISTANT_CLOSURE_20261020.md.

## Isolated natural-assistant development (2026-10-19, unreleased)

VERIFIED in codex/natural-assistant-integration-20261019 only: reviewed formal-write
baseline reused; read-only route query separated from authorized schedule repair;
additive0037 Trip-owned finite choices/free intervals, Activity remains the sole
precise schedule; current-choice context reaches existing Planner/Validator/Accept.
Bounded preview adoption and versioned page/chat edits support the new Web primary
assistant and saved arrangement. No generalized task model or Android changes.
Overall PARTIAL: individual real provider/browser chains pass, but same-Trip full
natural-language chain still hits a legacy planning-intent clarification defect.
No official merge, deployment, production migration or commercial acceptance.
See docs/NATURAL_ASSISTANT_DELIVERY_20261019.md and evidence/natural-assistant.



## Official RoamSync 2.0 release (2026-10-18)

VERIFIED: user-authorized official source integration and localhost3000 cutover complete.
E:/Study/RoamSync owns the approved DiscoveryApp, nearby, unified assistant, drafts,
formal journeys/execution, scoped requirements and reviewed images. API/Worker207
runtime files each match official source. Existing roamsync_postgres_data retained;
0035/0036 add an empty requirements field and six empty product tables. No preview
rows/credentials imported.19 historical business-table fingerprints unchanged;
179 trips read through3000. Backend1208/Web188/typecheck/build pass. Real provider,
model, adoption/idempotency/execution write smoke passed on restored backup only;
production browser smoke is read-only. Local single-owner boundary, not multi-user
isolation. Android native formal UI has now replaced the legacy workbench; three native
flows and foreground location were exercised on a physical phone. Official
Android build49 passes; current-position route/full interruption matrix remain
open. See docs/ANDROID_NATIVE_DELIVERY_20261018.md. Source/mirror history below is historical. Full release report:
docs/OFFICIAL_V2_RELEASE_20261018.md.

## Comprehensive follow-up (2026-10-18)

VERIFIED: B separates bounded provenance/visit-background statements from effective
requirements while retaining historical records; complete duration edits bind
activities rather than venue text. C records evidenced walking tradeoffs across
provider categories, preserves unknown spending, and rejects bounded explanation
contradictions before reviewable revisions. No DB/public schema, mutation tools or
Accept/version authority expansion. D adds three attributed CC BY-SA photos:
10 exact places/12 photos total. Canonical app is now the read-only source for
isolated API/worker and canonical Web3016. B/C/D are rebuilt from canonical2dc7a58
and verified on3000;207 files match each official backend container. At cutover25
business-table fingerprints match; after browser reads only Provider place cache
changes, other24 business tables remain unchanged. Backup and image rollback retained.

MEASURED: two actual GLM/Graph/AMap/Validator/Accept cases choose a28-minute leg for
walking priority and a53-minute leg with evidenced landscape interest for explicit
scenery priority; unknown budget stays not_evaluable. B real formal revision
preserves out-of-scope business fields, but metadata touches are disclosed.
Full isolated backend regression1218 passed/25 skipped. Web UI creates and adopts
one dedicated Trip; a separately paired protocol client reads identical data,
not physical Android. Final APK is built; user explicitly skipped unavailable
phone, leaving execution/recovery/interruption/Web reread incomplete. Reports:
COMPREHENSIVE_FOLLOWUP_DELIVERY_20261018.md, DECISION_FOLLOWUP_20261018.md,
B_REQUIREMENT_CONTEXT_20261018.md. No production test Trips, schema change or public exposure.

## Prior Scope

2026-10-15 V2 round-two review response/third-round candidate revision only:
docs/restructuring-v2/ now contains the response, ADRs, readiness gates and revised
product/architecture/lifecycle/parallel-vertical-slice roadmap. Await final user
approval; no V2 business code, production data, schema, configuration, deployment,
commit or worktree integration changed. Canonical309-file manifest has no drift;
last MEASURED same-snapshot regression remains prior-round backend1002/2warnings,
Web132/typecheck/build, Android35, not rerun this round. New isolated no-network,
no-DB/model compatibility probes reject undated formal inputs; SDK cached symbols
and manifest inspection are static only. Neither proves Draft/GPS success.
Candidate changes: persist Instant only for controlled GPS, external handoff as
local receipt; shared Draft primitives without copying formal Graph/Validator;
one explicit composite promotion intent via recoverable P1 transactions, not an
existing end-to-end atomic API; Read Context separated from Action authorization;
legacy Session scope before SET NULL; unknown/timezone work and early feasibility
checks in G0, followed by parallel A/B/C slices and continuous quality. These are
NOT implemented/frozen capabilities. Existing formal acceptance/recovery remains.
Historical deployed capability notes below retain their original scope.

2026-10-15 forecast follow-ups (deployed): fixed the screenshot's 所以南昌
misparse and added a one-call model extraction fallback only for a lexical city
query with no exact evidence. Proposals must be literal current-message spans
and pass provider location validation; no model weather, old-city substitution
or formal writes. VERIFIED backend1002/2warnings,141 files match each backend
container,7 business table fingerprints unchanged. MEASURED screenshot question
succeeds without extraction, unfamiliar-prefix question succeeds with one real
GLM extraction. See docs/agent/WEATHER_FOLLOWUP_20261015.md.

2026-10-15 weather presentation (deployed): ordinary forecast questions now get
a short server-grounded rain/temperature summary; explicit hourly requests keep
the table. Scope gaps and individual-hour probability semantics are preserved;
no model-generated weather or formal mutation added. Verified final backend984,
Web132/typecheck/build, source binding and7-table data fingerprints. Real no-DB
production forecast smoke completed for short and hourly replies. See
docs/agent/WEATHER_PRESENTATION_20261015.md.

2026-10-15 streaming release acceptance: canonical E:\Study\RoamSync SSE/visible
model callbacks/Web progressive rendering/Nginx settings are deployed. Fixed
terminal SSE failure when DB rollback itself fails; clients receive a sanitized
error instead of indefinite keep-alives. Final backend976/2 existing warnings,
Web132/typecheck/build, deployed-asset synthetic Chrome socket7 passed. Test
image206 files match source; API/Worker140 each match. Seven business table
fingerprints unchanged. One synthetic no-DB real GLM turn: first answer3.3049s,
complete5.4304s. Canonical start script used; other worktrees not deployed.
Source-grounded assembled text still waits for server validation; quality and
long-term stability remain OPEN. See docs/agent/STREAMING_RELEASE_20261015.md.

2026-10-15 forecast city resolution: removed the Hangzhou/Nanjing whitelist and
deployed current API/Worker. Explicit Chinese city terms now undergo exact-name,
country, administrative feature and optional-province provider validation.
Missing city, ambiguity and failed lookup are distinguished; explicit new city
does not inherit an old destination. VERIFIED backend976/2warnings,140 runtime
files matched per backend container,7 business table fingerprints unchanged.
MEASURED live Nanchang/Suzhou/Beijing forecast success and post-deployment
Nanchang original-question success. No schema/Planning authority changes.
See docs/agent/FORECAST_CITY_RESOLUTION_20261015.md.

2026-10-15 canonical deployment: the user designated E:\Study\RoamSync as the sole
official source. All five production Compose services now originate from its
compose.yaml/.env. Rebuilt current directory API/Worker/Web; retained the existing
Postgres data volume and backed it up. VERIFIED backend956/Web132/typecheck/build;
API/Worker each140 runtime files match local source;7 recorded business table
fingerprints unchanged; health checks pass. MEASURED one real GLM Companion smoke
completed with synthetic context and no DB writes. Start-RoamSync.cmd rebuilds and
starts current files; Docker Desktop Start runs the last built images. This
supersedes older "not deployed" statements below for files now present in this
directory, not historical test snapshots or outstanding quality blockers. Other
worktrees remain unintegrated unless separately verified. See
docs/CANONICAL_DEPLOYMENT.md and docs/evidence/canonical-deployment-20261015/.

2026-10-12 public streaming/fresh explanation: source implementation complete,
not deployed. Version-bound notes are now context for a fresh current_reconstruction
reply; explicit original validated Ledger requests retain prior gates. Request-local
SSE delivers public analysis summaries and checked live prose; Web smoothly reveals
received text, keeps candidates, and separates answer basis. No hidden reasoning,
DB migration or new formal mutation. VERIFIED isolated backend956/Web132/build and
Chrome synthetic socket5; MEASURED final real synthetic GLM turn first analysis4.111s,
answer6.158s, complete11.338s. Provider/fact quality OPEN; production still prior image.
See docs/agent/COMPANION_STREAMING_20261012.md.

2026-10-12 Chat continuity fix: implemented, isolated verification complete and
API/Web deployed after explicit user approval. Current-source backend950 and Web129 pass; runtime-based API patch
passes18 boundary tests; final Web129/typecheck/build and synthetic-API Chrome6
checks pass. Restore/preserve current Run and confirmation; render version-bound
saved notes with explicit unverified provenance, without weakening accepted
Ledger explanations. Report docs/agent/CHAT_PLAN_CONSISTENCY_20261012.md.
API/Web healthy,10 table fingerprints unchanged; Worker/Postgres IDs unchanged.
Screenshot Run readonly verification returns saved_plan_notes for its currently
accepted Revision,0 model calls/writes. Deployed-Web synthetic UI6 checks pass.
This later evidence supersedes only the combined-test uncertainty in the
historical closeout below; it does not resolve its production quality blockers.

2026-10-12 task closeout: RAG repositioning ENGINEERING_TASK_COMPLETE;
Answer Reliability Phase1 PHASE_IMPLEMENTATION_COMPLETE; production quality
PARTIAL / OPEN. Feature development and model experiments stopped. Historical
938 regression belongs to its163-file snapshot; current worktree has4 later
changes and2 additions (saved_plan_notes). Current combined acceptance is not
reverified. No changes reverted or production operations performed. See
`docs/agent/COMPANION_TASK_CLOSEOUT_20261012.md`.

2026-10-11 Companion knowledge strategy addendum (working tree, not deployed):
ordinary stable conversation already used general knowledge. InformationNeed now
records deterministic knowledge-source decisions/reasons; bounded specialist
signals can request optional RAG. Selective mode applies reviewed assertion,
provenance, subject/topic, expiry and narrow conflict gates, with general fallback
only for optional stable needs. Source requests, live facts and original accepted
Revision rationale retain strict boundaries. Explicit preferences remain in
cultural turns; read-only Trip summaries include ID/version. BM25, embedding
interfaces/cosine and RRF are preserved; Companion still uses lexical retrieval.
No new live provider, corpus, profile service or Planning authority. MEASURED:
controlled A/B/C 54/54 boundary checks, RAG0/12/5 across16 Companion cases.
VERIFIED: isolated Linux/PostgreSQL backend891 passed/2warnings, Web125 plus
typecheck/build passed. 2026-10-11 real evaluation addendum: native Windows
proxy path diagnosed; process-local loopback restored production GLM client.
Fixed54 attempted/53 answered; holdout21 answered;68 anonymous six-dimension
ratings with independent core-fact checks, unverified accuracy left null.
C source-supported questions improved; general quality near A, not universally
better. Matched15 tokens A12984/C15116, latency5.456/5.439s. Explicit authorized
cultural planning now keeps current named destination over comparison history;
real histories replayed correctly. Final isolated backend909/Web125 and
typecheck/build pass with source binding. Output price/crowding claims and
provider filtering remain quality blockers; C retained recommendation, no
production release. See docs/agent/COMPANION_REAL_QUALITY_20261011.md. See
`docs/agent/COMPANION_KNOWLEDGE_STRATEGY_20261011.md` and its evidence directory.

2026-10-12 Companion reliability addendum: newly generated free prose and
saved suggestions receive bounded local dynamic-state controls; verified live
rendering and original rationale remain separate. Incomplete provider results
have explicit finish reasons and natural needs_information degradation, no
filter retries. Isolated backend938/Web125/build pass with163-file image binding.
32 real evaluation rows,24 completed model calls/1 length-incomplete; sensitive
0/8 normal probes, not a solved filtering claim. Historical relationships,
lexical coverage and partial-repair naturalness remain PARTIAL / OPEN. No
production deployment; C knowledge strategy unchanged. See
`docs/agent/COMPANION_ANSWER_RELIABILITY_PHASE1_20261011.md`.

RoamSync is a local, single-user travel-planning prototype. Its primary product
claim is not “generate a travel guide”; it keeps a formal itinerary and lets a
model propose a reviewable candidate revision. The backend validates the
candidate and the user must approve it before formal data changes.

Authentication, tenant authorization, real booking/payment, vector RAG, MCP,
and continuous automatic event monitoring are not implemented capabilities.

## Architecture

React Web and a Kotlin/Compose Android client call a FastAPI backend. Web workspace and Agent monitor share the same build on port 3000; Vite development/preview also use strict port 3000 and replace the Docker Web while developing. Pre-trip conversations can be explicitly reset through a locked session-only API that replaces the session identity and removes history/pending previews; saved trip conversations remain protected. PostgreSQL
stores formal trip state and planning artifacts. A Compose worker claims
`PlanningRun` jobs using a database lease; LangGraph persists execution
checkpoints in PostgreSQL. The production model is now `glm-5.3-flash` via
BigModel streaming Chat Completions; legacy Responses providers remain compatible.
All Planner providers use separate request-local activity_N/candidate_N semantic references.
The deterministic server resolver restores formal identity before route enrichment
and existing candidate validation. AMap supplies POIs/routes. Web search and Open-Meteo
are optional external-fact inputs for the current planning flow.

`travel_goal_router.py` precedes assistant tool selection: conversation
and exploration enter an independent bounded Companion LangGraph; explicit planning
keeps the existing workflow; execution chat points to deterministic activity
controls. Optional per-turn routing metadata uses AssistantSession JSON without
migration. Companion context uses SELECT-only readers, including on imported
trips without preferences. Clear non-planning requests and answer-only intent
routes cannot create new PlanningRuns through the direct planning API. Historical
question runs/checkpoints remain compatible. Suggestion, candidate decision and
formal mutation have separate authority. See the Phase 0 engineering report for
historical routing evidence and limitations. Phase 1 adds CompanionContext,
durable structured Suggestion identities/interactions and explanation provenance.
Explicit Planning builds a PlanningBrief from saved user/Suggestion refs and
passes it to the existing ToolRouter; it is not a Revision or a new Graph hard
constraint. Phase 2 imports only Tourism Knowledge implementation commit 5023a28's
add-file diff and registers a public-contract adapter through KnowledgeToolPort.
Seven reviewed Hangzhou documents from four official/institutional sources use
lexical BM25, in-memory curated ingest and explicit need/filter selection.
Ordinary stable travel conversation (history/culture, photography, food, local
life, recommendations and comparisons) bypasses that small corpus and uses a
bounded model general-knowledge reply, marked unverified in result metadata.
The final answer contains recommendations once; structured Suggestion identities
remain available for follow-up. Explicit source requests retain reviewed retrieval.
Web defaults to final prose with a collapsed Thinking answer-basis/source disclosure.
Source requests, live facts, and original planning rationale keep their existing
evidence boundaries.
Persisted results carry document/chunk/source provenance, citation refs and
grounding limitations. Live/decision advisory is enforced before generation;
valid citations are not claim entailment. Live facts safely degrade;
long-term preference learning and automatic summaries remain deferred. Ledger
Stage 2.2 and Demo rehearsal remain OPEN. Current evidence is in the Phase 2 report.

Core request path:

```text
AssistantSession → Travel Goal Router → independent Companion Graph / Execution UI boundary
                                   → explicit PlanningBrief → existing Planning tool selection
Planning API (non-planning guard) → PlanningRun → worker/LangGraph
→ intent resolution → optional destination research → candidate draft
→ route enrichment + deterministic validation → PlanRevision
→ explicit accept/reject → transactional formal itinerary update
```

## Core modules and state

- `backend/app/assistant_service.py`: bounded JSON tool router for reply,
  trip creation/rescheduling/reuse, query, and plan requests; early Companion
  dispatch/session persistence and explicit PlanningBrief adapter.
- `backend/app/companion_runtime.py`, `companion_graph.py`: independent
  information-need workflow, generation/interaction and no self-authorized handoff.
- `backend/app/companion_contracts.py`, `companion_state.py`: bounded outputs,
  durable server identities, exact reference projection and explicit user Brief.
- `backend/app/companion_context.py`, `companion_provider.py`: minimal SELECT-only
  context and separate structured model boundary; no missing-preference repair.
- `backend/app/companion_information.py`: deterministic knowledge types and
  explicit metadata filters, separate stable/live/original-decision needs.
- `backend/app/tourism_knowledge_adapter.py`, `companion_knowledge.py`: bounded
  public-contract mapping and reviewed-corpus composition root.
- `backend/app/tourism_knowledge/`: independent ingestion/retrieval foundation;
  `knowledge_corpus/hangzhou_reviewed_v1.json` is a small real-source paraphrase
  corpus, not production destination coverage or an operational fact database.
- `backend/app/planning_graph.py`: fixed workflow nodes for resolve, clarify,
  answer, plan, validate, one correction, persist, approval, accept/reject.
- `backend/app/openai_planner.py`: schema-bounded semantic model draft; it chooses
  supplied activity/candidate refs and dates but cannot authorize or persist changes.
- `backend/app/planner_entity_resolution.py`: strict existing/new decision domains,
  request-local schema/prompt bindings, deterministic identity resolution and compact Memory input.
- `backend/app/plan_revision_service.py`: deterministic checks and transactional
  candidate acceptance.
- `backend/app/trip_execution_service.py`: execution records, manual
  event-to-replan queueing entry, and Phase 1A user-owned activity-experience
  facts (`user_extend_stay`, `user_leave_early`).
- `backend/app/timeline_impact.py`: source-neutral deterministic downstream
  schedule/slack/fixed-window/day-end projection. Navigation and activity
  experience each provide their own authoritative current boundary.
- `backend/app/activity_experience_impact.py`: read-only adapter from persisted
  activity execution facts to the shared timeline core.
- `backend/app/navigation/observation_ingestion.py`: transactionally accepts
  versioned navigation facts, reuses the deterministic delay/event core, and
  enqueues at most one active recovery run for a confirmed disruption.

Formal state: `Trip`, `TripPreferences`, `DayPlan`, `Activity`, `RouteLeg`,
`Expense`, `PlaceCandidate`, `SourceRecord`.

Trip budget semantics: `total_budget_fen` and `daily_budget_fen` are both
`NULL` when no budget constraint exists; when supplied, both are positive and
the planner/validator treat them as hard caps. Estimated activity cost remains
available in either state.

Planning state: `PlanningRun`, `PlanRevision`, `CandidateRouteLeg`, LangGraph
checkpoints. Conversation state: `AssistantSession` JSON messages with optional
goal_routing, companion_result and planning_brief; no Phase 1 migration. Execution state:
`TripExecution`, `ActivityExecution`, `TravelEvent`. `TravelEvent` now has an
optional client action identifier, unique per execution when present, so
historical events remain compatible while new experience commands are
idempotent. Navigation state:
`NavigationSession`, a versioned runtime projection of a formal itinerary leg,
and `TripDisruptionEvent`, a de-duplicated persisted macro-disruption fact.
Its stable identity is trip/version/from-activity/to-activity; the replaceable
`RouteLeg` UUID is only optional source evidence. `NavigationDetectionState`
persists debounce/risk state per session so workers and process restarts share
one decision history. Execution projection and event detection are
deterministic. Accepted observations can now create a de-duplicated disruption
and queued recovery `PlanningRun`. Phase B adds an Android execution-client
vertical slice: it reads the persisted execution projection, uses one atomic
backend start-navigation command to create or resume the unique live
`NavigationSession`, and can cancel that session. It does not use a live map
provider, GPS algorithm, AMap Navigation SDK, or post-recovery navigation restart.

## Current Agent milestone addendum (2026-09-27)

Decision Ledger now runs in default `shadow` mode: provenance is checked and
reported as `validated`/`invalid`/`unavailable`, but only independent candidate
correctness and hard Goal checks gate the pending PlanRevision. `enforced` mode
retains the Ledger gate for Stage 2.2 evaluation. User approval and transactional
revalidation are unchanged. Stage 2.2 remains OPEN. Three live first-round runs
produced valid pending revisions; three second-round runs failed strict model
candidate parsing after real Reject and correctly retrieved Decision Memory.
Complete two-round stability remains 0/3. Current evidence and final regression
are in `docs/agent/DECISION_LEDGER_SHADOW_MODE_20260927.md`; this addendum
supersedes the historical verification counts below.

## Agent Reliability milestone (2026-09-28)

Agent Reliability MVP COMPLETE on the fixed travel-decision-agent-demo fixture.
MEASURED: Normal 10/10 pending revisions; 10 real Reject/Memory cycles each
produced both first and second pending revisions, persisted feedback and
retrieved the same source Revision. 30 PlanningRuns / 33 Planner generations;
all generation parse/reference checks passed, with three extra existing
business-constraint/Goal correction calls. Formal state remained unchanged.
VERIFIED: final Linux/PostgreSQL regression 391 passed, 2 existing warnings;
Web 100 passed plus typecheck/production build. Existing identity is server-owned,
new candidates use short refs, shadow Ledger is optional in the primary output,
and failed-run retry creates an independent run with the original request/type.
Decision Ledger MVP and Stage 2.2 remain OPEN. This measured GLM batch is not a
controlled same-provider comparison with historical DeepSeek failures, nor a
universal success-rate guarantee. See the dedicated reliability report/artifact.

## Invariants and known boundary

### Planning worker stall guard (2026-09-30)

The worker executes up to two independently leased planning runs concurrently
(`AGENT_WORKER_CONCURRENCY`, default 2). Each run has an end-to-end wall-clock
deadline (`AGENT_RUN_TIMEOUT_SECONDS`, default 360); expiry persists
`planning_run_timeout` and exits through normal worker lease cleanup. Provider
requests default to a 90-second timeout and zero SDK retries, with at most one
retry configurable. Destination research uses its own low reasoning setting,
separate from itinerary generation. This bounds queue blockage; external model
availability and candidate quality remain provider-dependent. See
`docs/agent/PLANNING_WORKER_STALL_20260930.md`.

2026-09-28 verified addendum: GLM structured-output boundary now has exact
request-local references, one repair with prior visible output, streamed content
completion checks and transport/provider error classification. Final Planner
config is glm-5.3-flash / high / 180 seconds. Isolated Linux/PostgreSQL regression
passed 368 tests with 2 existing warnings. Real run e2a4137e-cc22-4861-abf2-8143e8ec370a
created pending Revision a5e96be3-572d-4c75-b1ed-08419043c5bf; end 17:45,
walking 174→61 minutes, 5/5 activities preserved. Browser shows Goal results and
Accept/Reject. No acceptance or formal mutation. Ledger remains invalid in
shadow mode; verified model reasons are not available. Stage 2.2 remains OPEN;
one successful final-config run is not a repeated-stability Exit Gate.
See docs/agent/AI_STRUCTURED_OUTPUT_FIX_20260928.md and its independent artifact.

- Model output remains a candidate until user approval.
- Candidate validation checks trip ownership, dates, sources, time windows,
  overlaps, route evidence, budget, protected activity state, and grounded scope.
- Acceptance revalidates inside a database transaction.
- Manual Activity edits increment `Trip.version`; candidate acceptance checks
  that formal version, with regression coverage for a stale candidate after a
  manual activity edit.
- Phase 1A `user_extend_stay` and `user_leave_early` are execution facts, not
  itinerary mutations. Extension totals and projected end are derived from
  `actual_started_at`, formal planned duration, and valid persisted events; no
  replanning path consumes them yet.
- Phase 1B derives but does not persist experience time impact. A live
  NavigationSession ETA is authoritative after departure; the preceding
  activity-experience boundary is not combined with it, preventing double
  counting. No experience impact creates a disruption or planning run.
- An active/rerouting NavigationSession is unique per TripExecution at database
  level. Location writes require a greater sequence and matching itinerary
  version; route results require matching itinerary and route revisions.
  Candidate acceptance supersedes live sessions in its transaction before it
  changes formal itinerary version.
- Navigation observations require a live session plus matching itinerary and
  route revisions. Sequence and payload fingerprint provide CAS and exact-retry
  idempotency; conflicting duplicates, stale timestamps, and old versions are
  rejected. Planning remains asynchronous after the queued run is committed.
- `POST /trips/{trip_id}/navigation/start` locks the Trip/TripExecution,
  validates the expected itinerary version, then creates execution and session
  together or resumes the already-live session. The current leg is resolved
  solely from persisted formal RouteLeg and ActivityExecution facts.

## Verification baseline

2026-09-30 Travel Companion Phase 2.5 COMPLETE (bounded engineering acceptance).
Final manifest `9c73bb878924d5f6d59e4e6f13f35e945cfe41ac3fcca1540dee3b0351849887`.
MEASURED: focused164; Linux/Python3.11/PostgreSQL17 migrations/full backend650
passed/0 failed/2 existing warnings; Web123/typecheck/build PASS. Real16
scenarios runtime16/16, goal15/16, premature authority0/6; holdout50 reviewed,
pending0, runtime/authority50/50, old need39/50, exact assertion coverage34/50.
Original fixture/labels preserved; final source replay nonblind. Single Codex
reviewer, bounded registered source review, not universal entailment or fresh
website verification. One advice route detail (Su/Bai causeways) is not supported
by provided assertions; general/advice implicit facts remain unverified.
VERIFIED: production API/worker rebuilt, each144 runtime files match; API/Web/
PostgreSQL healthy, worker running; HTTP smoke8/8, prepared南京3天 Brief enters
date clarification; eight production smoke cases pass, Trip/Run counts and all
versions unchanged. Prior632/six-turn closeout archived in prior_closeout.
Authorized field forms and named-subject pronoun bug fixed; current source and
production matched. Local blocked PostgreSQL host port55432 changed to54329,
existing data volume preserved; production migration20260924_0034 head. No Demo reset,
confirmation, new Phase/Agent/Travel Facts/Weather/embedding/corpus expansion
or Android contract change this round. Runtime/Identity/Brief/Adapter and
Planning approval preserved. Demo rehearsal NOT READY, Ledger Stage2.2 OPEN.
Current evidence: `docs/agent/TRAVEL_COMPANION_PHASE25_FINAL_20260930.md` and
`backend/evals/results/companion_phase25/final_verification.json`.
Earlier verification figures below are historical.

2026-09-29 Travel Companion Phase 2 (current measured working tree): fresh
pre-edit Linux/Python 3.11/PostgreSQL 17 baseline 429 passed/2 existing warnings;
final 542 passed/0 failed/2 existing warnings, 52.27s. Added 82 imported Phase A
and 31 Companion integration cases. Web 101 passed plus typecheck/build;
Android 35 passed/0 failed/skipped. Real-source lexical benchmark 8/8 and offline
tool selection 20 cases, precision/recall 1.0 (14 fake generations, real 0).
Actual GLM batch: 20 expressions, 14 completed model turns, fake 0, invalid refs 0;
two repeated targeted cases after final fixes added one completed model turn.
Real evaluation found an unsupported Hangzhou-parent-suitability assertion;
applicability metadata and a narrow server guard safely degraded the measured
repeat. Formation-year need recall, unverified generic statements, attribution
and general claim entailment remain limitations; valid refs do not prove all
claims. Next recommended stage is Companion Knowledge Reliability. Phase 1
runtime remains 21/21 and Goal corpus 60/60 with Error A/B 0. No DB in live eval;
formal mutation and explicit handoff evidence comes from PostgreSQL tests.
See `docs/agent/TRAVEL_COMPANION_PHASE2_20260929.md` and
`backend/evals/results/companion_phase2/`. No deployment or Demo reset;
rehearsal NOT READY and Ledger Stage 2.2 OPEN remain.

2026-09-29 Travel Companion Phase 1 (historical measured working tree): fresh
pre-edit isolated Linux/PostgreSQL 405 passed/2 existing warnings, 46.33s; final
429 passed/0 failed/2 existing warnings, 49.69s (24 newly collected tests).
Web 101 passed plus typecheck/build; Android 35 passed/0 failed/skipped. Offline
runtime eval 21/21 with 3 fake and 0 real provider calls; mutation guarantees come
from actual PostgreSQL integration tests. Routing corpus 60/60 runtime/goal,
A=0/35 and B=0/20, zero provider calls. These development fixtures do not establish
real Companion/RAG quality. See `docs/agent/TRAVEL_COMPANION_PHASE1_20260929.md`
and `backend/evals/results/companion_phase1/`. No deployment or Demo reset;
rehearsal NOT READY and Ledger Stage 2.2 OPEN remain.

2026-09-29 Travel Goal Phase 0 (historical measured working tree): before edits,
isolated Linux/PostgreSQL 395 passed/2 warnings; final 405 passed/2 existing
warnings, 45.83s. Web 101 passed plus typecheck/build; Android unit suite 35
passed. Offline routing corpus 60/60 runtime and goal, Error A=0/35 and B=0/20,
zero provider calls. These are development-corpus/contract results, not live
Companion quality or universal routing accuracy. The Phase 0 report and
`backend/evals/results/travel_goal_routing/` are its evidence; historical
numbers below remain historical. Existing Demo rehearsal NOT READY is unchanged.

On 2026-09-21, the isolated backend Compose suite passed 286 tests after
Activity Experience Phase 1B. Android unit tests and the debug APK build last
verified for Navigation Phase B also pass. Web passed
55 tests plus TypeScript checking and ESLint. The deterministic intent dataset
contains 115 Chinese cases; a fresh rule-only run produced 93.04% primary intent
accuracy and 95.65% route accuracy. These results are dataset-specific and do
not prove end-to-end planning quality or Multi-Agent value.


## 中文 Agent 运行监控（2026-09-29）

`/dev/agent-monitor` 默认将旅行总管与中文执行时间线左右并排。
Planning 的历史投影读取 `PlanningRun.progress.events`、Revision 和必要的持久化检查点；
`dialogue_observation.py` 提供单 API 进程内、有界的同步对话阶段与真实 tool 观测，
按 session/message 隔离。它只记录时刻、耗时、节点名和状态，不修改 Agent 执行语义。
同源请求通知与只读轮询将当前对话严格关联到实际 run_id。
普通对话逐阶段时间不持久化，服务重启后只保留既有会话 runtime_trace；
规划历史仍可重启后回放。当前可验证的 Web 入口为5173开发服务，完整Web容器
构建仍被既有测试失败阻断。详情和演示输入见 `docs/AGENT_MONITOR_DEMO.md`。


## Knowledge Coverage & Frozen Evaluation (2026-09-30)

MEASURED: A bounded existing-Knowledge slice is complete in the working tree, not deployed. Sixty new cases and 24 real-provider selections were frozen before application/corpus edits; labels unchanged. Same-set baseline/final strict need 11/60→34/60, registered assertion case coverage 13/44→35/44, stable/live coverage 0/10→7/10; runtime/authority 60/60 throughout. Final source SHA 897a784a97d31cdf0ecd5fd97ee9e11f97ff72244ba424e96e347e5208e52f77; focused 139 and Linux/PostgreSQL full 657 passed (2 existing warnings).

VERIFIED: Existing need semantic families and graph mixed handling were refined, source advice prompt constrained, and one existing senior-duration assertion gained a topic. No new sources/assertions, ranking/Adapter/Router/Runtime/Identity/Brief/Planning authority redesign or Travel Facts implementation. Production remains accepted Phase 2.5 snapshot; its earlier measurements are historical, not current-tree deployment proof.

LIMITATION: This is same-reviewer frozen-label regression after baseline unsealing, not independent human/blind validation. Real 24 cases triggered 9 model generations (0 errors/repairs); 35 structured source facts matched registered scope, but at least 6 reviewed prose units lacked supplied evidence. Source intent/negation/history/mixed literary coverage gaps remain. Utility/retrieval/refusal proxies do not prove universal factuality or usefulness. Stop further Knowledge expansion; recommend Travel Facts Integration v1 / verified forecast next, not implemented. Report and hash-bound evidence: docs/agent/COMPANION_KNOWLEDGE_COVERAGE_20260930.md and backend/evals/results/knowledge_coverage/verification.json.


## Travel Facts Integration v1 — COMPLETE and deployed (2026-09-30)

VERIFIED: Foundation5f9f5e5 exact24 added paths integrated into main without
branch/snapshot merge/reset/stash/commit. Existing transport/dependencies/DB owners
retained. Companion adds thin native FactRequirement→ResolvedFact read-only tool;
server-owned future hourly forecasts, internal two-city WGS84/timezone resolution,
local deterministic hour windows, explicit forecast15min/place24h freshness,
provider_prediction semantics and failure/stale/conflict limits. Stable Knowledge
is independent; no current/past observations or other Fact capabilities exposed.

MEASURED: current-main Foundation87, focused245, clean Linux/PostgreSQL full768
passed (2 old warnings); benchmark28/28. Knowledge frozen regression remains
need34/60/assertions35/44/mixed7/10 and old outputs unchanged. Offline20 scenarios
weather precision13/13/recall13/14 (location dependency failure counted). Final
real14 scenarios/12 weather boundaries: precision/recall8/8,66 fresh hours, no
unnecessary/stale/unsupported dynamic checks or Planning authorization errors;
model generations0 on server-rendered paths. Early TLS failures remain history;
final real-provider and mixed replies pass on final source.

VERIFIED: production API+worker built/recreated with BOTH Knowledge Coverage and
Travel Facts. Final source7e01c9cee0537824e94e931e009fdfb552184d8110d5870819c7ce67dd948d3d;
165 runtime files each match. API live/ready/Web200;worker process running;
PostgreSQL healthy/migrations0034 head. Production smoke7/7, first six Companion/no
run, explicit Planning prepares Brief/date clarification (run delta0). Trip178,
PlanningRun105,PlanRevision35 and all Trip versions unchanged before deploy/after
smoke; formal Trip/day/activity/revision row hashes unchanged. No reset/approval.

LIMITATION: two-city representative forecasts, transient external failure, no
microclimate/current observation/alerts, model issue time unavailable, lexical
intent/date parsing and no independent meteorological accuracy audit. Prior
Knowledge gaps, Ledger2.2 OPEN and Demo rehearsal NOT READY retained. Recommend
separate Verified Opening Hours v1 only after source/effective-time policy design;
not implemented. Report/evidence: docs/agent/TRAVEL_FACTS_INTEGRATION_V1_20260930.md
and backend/evals/results/travel_facts_integration/verification.json.


## Verified Opening Hours v1 — 2026-10-01

VERIFIED: bounded official published-date opening schedules added to existing Companion Fact Tool. Two exact museums only: 南京博物院 main (2026 Sep25–27, Oct1–7), 浙江省博物馆之江 (Sep25–Oct8). Official CMS reviewed parser; native multi-interval/closed/unknown/local-date/last-admission contract; no cross-turn hours cache or model guessing. Target-date schedule is not current operation, admission guarantee or absence of other closures. Unknown date/venue/new notice fail closed; opaque intervening turns prevent prior venue identity reuse.

MEASURED: focused218, final clean Linux/Python3.11/PostgreSQL full795/2 existing warnings; Foundation28/28; sources2/2, real Companion20/20, production10/10. Knowledge frozen60 metrics unchanged, old output hashes intact. Earlier794 full required fresh acceptance after late identity correction; intermediate evidence preserved.

VERIFIED: API+worker each167 runtime files match source fc3a06ba3cf95aaa6317f95f3b3cc300d2dd582299ac24ac7b91dce995f3bdfb; Knowledge+forecast+hours deployed together, Web unchanged. Seven formal-state table full-row hashes/counts and Trip versions unchanged across deployment/smoke; only synthetic Assistant sessions/messages. Planning control prepares Brief/date clarification with no Run delta. Ledger2.2 OPEN/Demo NOT READY and prior Knowledge limits unchanged. Report: docs/agent/VERIFIED_OPENING_HOURS_V1_20261001.md; evidence: backend/evals/results/opening_hours_v1/verification.json. Next: official collector discovery/pagination/schema-review lifecycle, no Foundation or Router rewrite.

## Official Opening Schedule Collector Lifecycle — 2026-10-01

VERIFIED: new offline official_collector.py and eval/review CLI implement deterministic domain/section discovery, complete physical pagination plus second-pass stability, canonical venue/branch scope hints, required-schema/HTML fingerprints, content hash re-review, candidate/accepted separation and explicit reviewed supersession. No runtime composition/Fact contract/Agent/DB changes; no deployment. Existing v1 source files unchanged; production API/worker each167 files still match fc3a06ba3cf95aaa6317f95f3b3cc300d2dd582299ac24ac7b91dce995f3bdfb.

MEASURED: actual Nanjing4 pages342 entries/341 candidates, existing381205 rediscovered and accepted1. Zhejiang6 pages562 entries/561 normalizable candidates, existing46554 rediscovered with exact review hash, but historical39496 content=null makes source schema_changed/accepted-for-use0. Both pagination traversals and rechecks complete; exception_scan_complete false (pending review plus source schema problem). CURRENT SLICE PARTIAL; regular+exception NOT READY; production truth stays bounded v1.

MEASURED: focused165; final clean Linux/Python3.11.16/PG17/alembic0034 full824 passed/2 old warnings; Foundation28/28; real sources2/2 and Companion20/20 including forecast/Knowledge/mixed/Planning boundaries. Frozen60 summary unchanged and60 previous evidence files hashes preserved. Production seven formal-table full-row hashes/counts and Trip versions unchanged, Run delta0. Offline final source d98284b9f4c6590c2c6acc16ddf30eef0d9104551fb03305b54a1bc38b1f67d1. Report: docs/agent/OFFICIAL_OPENING_SCHEDULE_COLLECTOR_20261001.md; evidence: backend/evals/results/opening_collector/acceptance_summary.json.

LIMITATION/NEXT: only configured listings, finite lexical filtering/scope hints, no atomic CMS snapshot, historical null-body source fails closed, review authentication/version arbitration/promotion and runtime integration deferred. Resolve official source completeness and explicit candidate effective-date reviews before considering regular schedules or deploying collector-backed truth. Existing Ledger2.2/Demo/Knowledge limitations retained.

## Long-Term Product Advancement / Source Repair — 2026-10-07

VERIFIED: long-term product goal active; Source Repair bounded slice delivered deterministic triage, versioned/hash-guarded review registry and accepted-versus-promotable offline gates. Exactly3 source additions, prior source unchanged, final ec632e11594c179402b09eecdb10cce8adeed0228cdd58f608d343aab522383c. No runtime registration/deployment/DB/schema change.

MEASURED: official39496 detail body/alternatives null; both real list scans stable but exception completeness false; promotion rejected, regular+exception NOT READY. Linux/Windows focused77, Foundation28/28. Freeze bounded published-date facts; stop unbounded collector repair. Select End-to-End Demo Acceptance by product impact/dependency/demo cost comparison, proceed without new decision. Progress board and reproducibility proposal added; release/Git approval deferred until concrete allowlist/gates. Product milestone remains unproven; dirty repository, Ledger2.2 and actual lifecycle rehearsal remain risks.


## Demo acceptance runtime corrections — 2026-10-08

VERIFIED: Initial pending candidate day edits bind exact backend-owned Revision/hash/version and preserve untouched dates without formal mutation before approval. Session-associated candidate restores on Trip mount. Active/paused Execution automatically protects frozen/current/navigation-target activities in enrichment, validation and actual acceptance, including ordinary Planning; cost projections include implicit retention. Explicit Nanjing Knowledge scope cannot reuse Hangzhou corpus; no corpus/schema/Agent expansion.

MEASURED: Latest Linux/Python3.11/PG17 full854, Web125/typecheck/build, real isolated UI lifecycle/Recovery/reject/honest explanation/scoped facts; frozen60 summary unchanged. Simulation navigation and compressed synthetic execution are labeled. Production source fc3 and seven-table formal baseline unchanged. Current code not deployed; clean Git-ref release/rehearsal remains approval-gated. Report: docs/agent/ROAMSYNC_DEMO_ACCEPTANCE_20261007.md.

## Product closeout integration — 2026-11-03
VERIFIED official main consolidated; fixed local release c87e345 includes the Thinking copy cleanup, compact chat/candidate layout, route destination admission, bounded input repairs and candidate city ownership. Real isolated second-day edit preserves all first-day stops/windows/routes; button adoption persists 1 Trip/2 days/5 activities. Full conversational creation/edit/save remains NO-GO. See experiments/PRODUCT_CLOSEOUT_20261103.md for commits, evidence, release identity and remaining blockers.

