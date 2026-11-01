# 问题 A 图片交付闭环：实施与3000验收记录

状态：VERIFIED，已发布3000，供用户本人验收。固定业务/发布源码ea84c04f112759cd651ed1e1e65f0fa0f97fd3bf；包含6ee0f7f协议修复、0ba8dab显式图片任务与反馈、799804f浏览器慢加载修复。此前NO-GO为历史阶段。本轮没有实施地图问题B。

## 最终行为

- 显式看真实照片是独立任务：优先有效模型主题，缺失时从当前已校验的文字参数、已确认地点、绑定候选恢复。引用、图片话题讨论、拒绝图片不当作请求；未知身份/地域/类型保守澄清。不会仅因模型漏可选字段而静默当作已交图。
- 隐式需求仍由Companion同一次回答选择，不用关键词强制所有景点介绍配图。候选咨询、普通回答、执行后回复复用收尾。没有新增模型调用阶段。
- presentation.image_delivery记录requested、lookup_started、admitted_count及not_requested/subject_unclear/no_resource/unavailable/awaiting_browser。media_attempts保留定位、准入、网络等内部原因。找到资源只表示已准入待浏览器处理，服务端不记录“用户已看到”。
- 浏览器按消息ID、正文指纹、资源URL/身份绑定onLoad/onError。加载中一行提示，成功直接展示照片/主题/署名，无成功通知；无资源、检索异常、浏览器加载失败分别反馈，正文与候选不受影响。刷新重新加载已存资源，不重新检索。
- 模型被明确约束不描述媒体交付。最终正文冻结前，仅在媒体答复中移除已知界面猜测、能力拒绝及内部配图流程句，保留其他旅游句子；正文、块、指纹来自同一最终结果。没有第二次模型审核/改写。
- 保留本地审核优先、Commons单来源、许可/作者/来源/主题/城市准入、两主题上限、4秒服务端预算、缓存与并发/取消/版本保护。显式请求缺稳定正文锚点时，以已确认主题标注的请求展示位兜底；不新增主题介绍段。

## 验证层级与结果

| 场景 | 层级 | 真实结果 |
| --- | --- | --- |
| 原艺圃消息无媒体字段 | 录制模型正文确定性回放＋真实Commons＋隔离SQL＋聊天页 | visual_subjects仍为空，收尾从原绑定候选恢复艺圃/苏州，实际查找、准入1张并显示。不是人工注入图片，也不是新实模问答 |
| 原艺圃问句＋有效苏州候选 | 真实模型/API/Commons/隔离SQL/聊天页 | 实际检索并准入艺圃照片；模型的两种不当交付说法被发现后做窄范围修复，原失败答复/记录保留 |
| 远香堂原题 | 真实模型/API/Commons/隔离SQL/聊天页 | 自主选择远香堂/architecture/苏州，准入并显示1张；额外拙政园主题因位置歧义省略，未强制增加图片 |
| 泉州原题＋苏州候选 | 真实模型入口＋冻结基线对照 | 本次选择JSON在read_tasks.0多写reason_code，被校验拒绝，未到媒体阶段。相同输出在a4e6d55与当前均失败，作为独立旧故障记录，没有放宽来源/Schema。不是“Commons无图”的省略。地域优先规则另有确定性测试及此前6ee0f7f真实泉州范围证据 |
| 情绪聊天 | 真实模型/API/SQL/聊天页 | 未选媒体；没有图片、地图或建议卡片，也没有额外图片状态提示 |
| 候选修改后回复 | 真实授权命令/地点服务/准备/发布/模型/SQL/聊天页 | v2→v3，第二天留园换艺圃，第一天stops/windows/routes完全相同；未正式保存。后回复艺圃主题得到保留，因位置歧义省略，未强制配图 |
| 无合格资源、检索超时 | 定向故障注入＋真实prepare/SQL/聊天页 | 分别呈现无可靠照片、暂时无法获取的提示。明确不冒充真实Commons无结果案例 |
| 浏览器资源失败/慢加载 | 实际聊天页中阻断/延迟现有真实资源 | 失败提示准确、正文完整；15秒延迟后仍处于加载中，随后实际HTTP200并显示，未伪造加载成功 |

最终后端定向146项通过，含真实隔离PG消息/候选/取消保护；Web定向20项通过，typecheck/build通过；固定发布构建57文件354项全通过。没有全项目重审计、Planner重构或额外审核模型。

## 资源身份与呈现

艺圃：Commons文件81986439，File:苏州艺圃园林区2019.jpg；SHA1 ac82acb63ff1fa29cb4677560377facd15cc9927，作者ScareCriterion12，CC BY-SA 4.0。来源页https://commons.wikimedia.org/wiki/File:%E8%8B%8F%E5%B7%9E%E8%89%BA%E5%9C%83%E5%9B%AD%E6%9E%97%E5%8C%BA2019.jpg 。元数据同时包含“苏州艺圃”及Garden of Cultivation, Gusu District, Suzhou。使用Commons缩略图，按比例展示，保留作者、来源、许可与修改说明；标注“来源元数据校验”，不是人工审图或现场核实。

远香堂：Commons8222353，SHA1 365b21090cd2485c896ec3f830a23da5a7c50c2e，外史公（Liu Runen），CC BY3.0；同样按精确主题及苏州准入。没有给验收地点增补静态图库。

正式3000最后一次浏览器提交“苏州艺圃的照片有吗，给我看看。”，会话b278a065-ad4c-47c6-aff9-42e08c339663，消息9ca04320-1235-4f5a-a1c1-9a53d0d860bd。普通lookup/poi回答最终进入共享收尾，实际检索/准入1张；保存关系为`{"after":"b0","type":"image","ref":"image-0","placement":"request"}`。正式浏览器实际HTTP200、图片自然宽360px/float right；390px宽328px/float none，无溢出。刷新正文/presentation完全一致，阻断图片后仅显示失败提示，正文一致。

证据根目录：artifacts/media-delivery-20261101。browser-report.json为逐消息ID定位的隔离八场景；production-report.json为最后一次正式新聊天；production-browser-report.json为既有正式消息延迟15秒的恢复验收。production-yipu-desktop.png、production-yipu-mobile.png、production-yipu-load-failure.png为正式聊天截图，非单独打开图片。

## 保留的失败与限制

首次正式新消息已准入但即时图片未加载，刷新可加载，production-initial-failure-report.json保留。不能从该记录精确区分当时网络失败与12秒截止；幂等SSE重放确认呈现数据和SQL完全相同。本轮额外发现12秒客户端计时会提前移除仍在加载的图片，已移除，只依据实际load/error，增加慢加载测试；最终新聊天及延迟加载均通过。服务端4秒预算未变。没有用重复模型请求挑选同一版本的成功案例；修改原因与失败答复有本地记录。

独立旧选择/来源绑定故障仍在，包括泉州上述入口；旧地点输出模板及一般知识逐句准确性未扩展修复。地图B未动。旧历史回复不会自动补图或回写修改。外网不可达时仍可能加载失败，界面如实反馈；测试Edge使用项目原有代理启动参数，未修改系统代理，也未控制用户桌面浏览器。

## 发布、安全与回滚

main已快进集成原修复分支；按既有start-roamsync.ps1 -ReleaseRef ea84c04发布。最后产物核验artifacts/release-verification/20261101-102754-300.json通过。API/Worker镜像24a7bd106710ed04d893c869a60b91fb83e8f9d354e9db1b0b1c858db11793bb，Web4f53a4647b9b86833d8794ec76580e5dc9b7f10417112350eaaadf9d25112c3a。

备份E:/Study/RoamSync-backups/media-delivery-20261101含正式dump、可恢复原用户文件/哈希、previous-images.json与固定旧镜像tag、隔离实测dump。正式dump在独立PG恢复成功。发布及实聊后仅assistant_sessions、v2_content_places有变化；其余表指纹一致，182正式旅行及候选/正式采用/迁移不变，原73项用户文件哈希差异0，启动脚本未改/提交。所有变化在post-release-safety.json列明。

回滚命令：`python scripts/rollback-release.py --backup E:/Study/RoamSync-backups/media-delivery-20261101`，恢复a4e6d55镜像、保留当前数据库；未执行回滚。不操作3002、GitHub或Obsidian。本项完成后停止，等待用户验收，不进入B或其他任务。
