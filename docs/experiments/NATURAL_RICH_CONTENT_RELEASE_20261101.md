# 自然图文混排：main合并与3000发布

状态：已发布本机3000，可进入用户验收。不是整产品全场景验收通过。业务排版提交ca6eea1，固定发布提交a4e6d55c8c4b2ff6050358d485da6ae2a8610ca7，分支main；此前NO-GO为历史状态。

## 本次改动和验证

- 现有分支快进合并main。图片在关联正文块右侧浮动，文字继续环绕；宽度34%、最大360px，窄于620px的回答区域取消浮动。移动端单列，无大面积右侧留白。地图仍在对应正文块后，顺序绑定不变。
- 后端定向121通过，含真实隔离PG媒体并发/取消/候选变化；Web定向45通过。发布构建初次双工作进程3项旧导航/刷新测试超时，346通过；保留失败日志。改为单工作进程后56文件349项全通过，未延长超时、跳过测试或放宽断言。type/build通过。
- 隔离正式历史dump恢复；真实API/SQL六组浏览器验证（非HTTP夹具）通过：目的地、地图、食物、情绪、候选咨询、候选发布。sql-browser-report.json记录消息presentation逐项匹配、刷新正文一致、图片实际加载和移动无溢出。
- 有效旧候选v2在隔离库真实执行“留园换艺圃”，发布v3；第一天stops/windows/routes逐项不变，自然后回复dialogue_status=complete，presentation已存SQL，正式trips=0。候选咨询的图片因跨段歧义正确省略，发布后模型未选图片；未伪称Planner每次配图。
- 情绪新实模回复没有媒体及建议附件。食物原回答跨段且无唯一合理位置，仍无图，不能把其算作食物图发现成功。没有修改Planner/Validator/CAS/正式保存或意图识别。

## 3000实际浏览器

独立无头Edge，不使用用户桌面配置或控制用户浏览器。记录在artifacts/rich-content-release-20261031：production-chat.json、production-read-report.json、production-chat-desktop.png、production-chat-mobile.png。

实际聊天单主题远香堂照片已取得、持久化并显示：Commons文件8222353，SHA1 365b21090cd2485c896ec3f830a23da5a7c50c2e，作者外史公（Liu Runen），CC BY 3.0，绑定b0。正式页面照片HTTP200，桌面float=right、宽360px；390px下float=none、宽328px，无横向溢出；刷新正文一致。

失败也保留：首次脚本未等新会话初始化，未发送模型请求；首次复杂问题被旧地点校验澄清；简短园林介绍的远香堂搜索超时、正文保留；最后单主题请求成功。未无限重复挑成功输出。正式页面最后只读重载不调用模型。

网络限制：无头Edge直接连接thumb.wikimedia.org出现ERR_CONNECTION_CLOSED。采用项目.env已有CONTAINER_HTTPS_PROXY映射为本机127.0.0.1，仅作为独立测试浏览器启动参数，未修改系统代理或产品代码后HTTP200。本地浏览器必须具备可用Wikimedia访问路径；断网/阻断会隐藏图片，不保证任何主题每次有图。

正文仍有既有地点分支把建筑当商店查询后追加缺地点提示，以及模型一般知识未逐句核实等质量限制；未扩展修改。旧预算续办问题的冻结基线对照见NATURAL_RICH_CONTENT_FINAL_20261031.md，本次用有效候选独立验证后回复链路。

## 发布、安全与回滚

按既有start-roamsync.ps1 -ReleaseRef a4e6d55发布，未改用户启动脚本。产物核验artifacts/release-verification/20261031-195229-378.json全部通过，API/Worker/Web健康。

API/Worker镜像6e5c30775013f333d71e061c51d5c9eb430cd914b22c352a42fea6f8134f15cd；Web fcb225da76b424dcfe1680dbff685d1f59fb2f4be7be567eda9f30f237a0b2b7。

备份E:/Study/RoamSync-backups/rich-content-release-20261031：formal.dump、previous-images.json、全部表前后指纹、隔离实测dump。正式dump隔离恢复成功，全部表指纹一致，182条旅行。发布/实聊后旅行、日程、活动、偏好、费用、候选、正式采用及迁移指纹均未变；变化仅新聊天、地点读取缓存及既有Worker的proactive检查状态，changes-after.json明确记录。不是“全表无变化”。用户原未提交/未跟踪文件按原备份清单哈希差异0。

原02e0d8b API/Web镜像已按固定tag保留；需要回滚时用既有scripts/rollback-release.py --backup E:/Study/RoamSync-backups/rich-content-release-20261031，保留当前数据，不恢复旧dump；未实际执行回滚。临时隔离服务/容器已备份清理。

未操作3002、推送GitHub、写Obsidian或进入其他产品项。main上后续记录提交只包含验收脚本/文档，不改变上述运行版产品源码。
