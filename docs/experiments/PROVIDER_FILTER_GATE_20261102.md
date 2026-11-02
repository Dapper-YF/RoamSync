# 独立正文块实施前置门禁

用户已批准采用独立块和部分成功契约。本轮执行首先核对上一轮明确保留的条件：模型最终过滤是否可能要求撤回先前块。结论是当前GLM接口无法证明此前正文不可撤销，因此停止运行时实施，仍NO-GO，不发布3000。

## 官方协议证据

2026-11-02读取智谱官方对话补全文档及其Markdown/OpenAPI正文：
https://docs.bigmodel.cn/api-reference/模型-api/对话补全
https://docs.bigmodel.cn/api-reference/模型-api/对话补全.md

finish_reason的sensitive表示安全审核拦截，并明确让调用方判断是否撤回已公开内容。这不等于每次sensitive都要求撤回所有前文，但也没有提供此前块已终局通过、无需撤回的承诺。不能将它等同于网络中断。文档未给出本路径可用的逐块审核提交水位。

## 代码验证

model_client在读取delta.content时立即调用on_content，到流结束后才按finish_reason判断completed/incomplete。新增test_glm_complete_looking_block_can_precede_terminal_filter：用可控异步门先交付完整JSON和完整自然句，再交付sensitive/content_filter。断言前缀回调发生时请求尚未完成，而最终状态仍为incomplete。这是协议反例测试，不是真实模型过滤录制，不证明具体普通问题必然遭过滤。

独立块Schema可以解决后续额外字段或格式失败不影响前块的契约问题，但不能据此消除供应商最终过滤。现有路线/来源词法控制不是内容审核器，不能替代该终局信号。少量正常实模成功也无法证明永远不会发生晚到过滤，因此没有为此消耗模型或制造浏览器成功数字。

## 实施结果

仅新增回归与此证据记录；运行时仍为5b5eaf4，已有Thinking/session_update/reset/取消/图文全部保留。没有修改Planner、Validator/CAS、地图或布局。独立正文提交尚未启用，用户仍未获得模型完成前不可撤销正文。正式3000保持ea84c04。

可继续的两种条件：供应商提供适用于当前模型的已审核、不可回溯否决的块级交付保证；或者明确改变产品要求，允许最终过滤时撤回已展示内容。后者违背本轮原定不可撤销目标，本轮没有擅自采用。未增加第二模型/审核调用，也未更换供应商。
