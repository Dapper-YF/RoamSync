# 「发现」社区内测与发布手册

## 邀请内测

在 `E:/Study/RoamSync` 使用独立账号数据库，先执行 `alembic upgrade head` 和 `python -m app.auth init-db`。设置 `ROAMSYNC_AUTH_MODE=isolated_test` 与 `ROAMSYNC_AUTH_REGISTRATION_ENABLED=0`。为受邀成员执行 `python -m app.auth provision-test-account --identifier tester@example.test`。按提示设置密码并通过受控渠道交付。

1. 给首位系统管理员使用 `python -m app.auth bootstrap-staff --account-id <UUID>`。当事人将一次性显示的密钥录入认证器。
2. 系统管理员从 Web「账号与安全」进入「社区管理后台」，完成动态验证码校验。在「用户」中授予至少两位不同账号「社区管理员」。分别在受控终端执行 `python -m app.auth enroll-staff --account-id <UUID>`。需要更换认证器时加 `--rotate`，妥善处理旧设备。
3. 先验证文字内容和路线，再设置 `ROAMSYNC_COMMUNITY_UPLOADS_ENABLED=true` 开启图片。Compose 采用持久社区媒体卷。原生部署以 `ROAMSYNC_COMMUNITY_MEDIA_DIR` 指定独立绝对目录，只授予 API 进程所需权限，并纳入备份。目录置于静态站点根目录之外。重新载入服务后检查「社区设置」。

动态验证码检查仅绑定当前 Web 会话，15 分钟后需再次验证。社区管理员处理内容与案件。系统管理员分配角色、查看审计和切换只读。有双重职责的人员分别持有两项授权。

## 值守和恢复

- 在「举报案件」查看优先举报，比较被举报版本和当前版本，记录处理依据。申诉由另一人复核。运营概览显示未处理数量、最早等待时间和处理时长，超过 24 小时的案件会在 API 日志中汇总提醒。
- 暂停发帖、编辑和上传时，在后台切换为只读。原作者可以撤回，用户仍可以举报和申诉。涉及媒体文件时保留现有审核记录，从管理页面下架。
- 草稿图片至少 24 小时后进入清理。过时、无举报引用的媒体按 90 天清理，已解决案件按 90 天清理，审计通常保留 180 天，未结案件和申诉保留相关证据。定期核对数据库与媒体目录，确认老备份保留策略适用于两者。
- 备份同时包含 PostgreSQL 和媒体卷。在隔离环境恢复后比对帖子、举报、导入回执、审计和图片散列，并验证旧下架链接继续不可访问。回退选择能识别帖子状态的版本。必须回到早于 0049 的版本时，先在入口关闭整个社区页面、社区 API 和媒体读取路径，并保留当前数据库和媒体卷。

## 公共环境准备

- 使用独立 `roamsync_prod_*` 数据库及生产标记，设置 `ROAMSYNC_AUTH_MODE=production`、真实 HTTPS 来源和独立认证密钥。现有 Compose 为本机内测，原 Windows 账号模板对应演示模式。正式账号数据、媒体卷和密钥使用独立部署配置。
- 通过加密 SMTP 配置 `ROAMSYNC_AUTH_SMTP_HOST`、`ROAMSYNC_AUTH_SMTP_PORT`、`ROAMSYNC_AUTH_SMTP_USER`、`ROAMSYNC_AUTH_SMTP_PASSWORD` 和 `ROAMSYNC_AUTH_SMTP_FROM`。SMTP 使用隐式 TLS，端口默认 465。在限制访问的入口短时启用注册，验证真实邮箱注册、密码重置和正式管理员二次验证。确认之前将公开注册保持关闭。
- 公共环境注册默认关闭，社区写入还需要明确设置 `ROAMSYNC_COMMUNITY_PRODUCTION_WRITES_ENABLED=1`，并在后台开启写入。图片上传有独立开关。开放之前验收 HTTPS、实际邮件投递、下架校验、只读切换、回滚、存储告警和人员值守，确认发布规则和用户投诉入口。
