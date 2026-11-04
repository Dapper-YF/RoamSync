"""Continue a pending preview after field answers; never carry save authority."""
import re
from app.conversation_candidate.commands import CandidateCommand, validate_command


class PreviewNeedsInput(ValueError):
    def __init__(self, message, *, fields=()):
        super().__init__(message)
        self.fields = list(fields)


def resumable_request(envelope, history, candidate=None):
    """An old request is context only until this turn binds a follow-up."""
    pending = envelope.conversation_memory.get('pending_generation') or {}
    if (not pending.get('blocker') or pending.get('topic_id') != envelope.topic_id
        or pending.get('blocker', {}).get('kind') == 'version_conflict'
        or not any(str(t.get('id')) == pending.get('message_id') and t.get('user') == pending.get('request') for t in history)):
        return None
    if pending.get('draft_id'):
        if candidate is not None and (candidate.get('draft_id'), candidate.get('version')) != (pending['draft_id'], pending.get('draft_version')):
            return None
    return pending


def bind_followup(envelope, history, message, decision):
    """Model chooses the relation; server limits it to the existing operation.

    No client context, assistant suggestion, old save instruction or cross-topic
    request can mint authority. Publication still checks the exact Draft version.
    """
    envelope._continuation_request = None
    if decision.task_followup not in {'resume', 'cancel'}:
        return
    pending = resumable_request(envelope, history)
    if (not pending or decision.pending_request_id != pending.get('message_id')
        or decision.followup_quote.strip() != message.strip()):
        raise ValueError('未完成任务的来源已变化，请重新读取当前对话。')
    if decision.task_followup == 'cancel':
        if any((decision.candidate_command, decision.planning_draft, decision.creation)):
            raise ValueError('取消任务不能同时执行旧操作。')
        if pending.get('run_id'):
            envelope.conversation_memory['last_execution'] = {
                **envelope.conversation_memory.get('last_execution', {}),
                'run_id':pending['run_id'], 'conversation_cancelled':True}
        envelope.conversation_memory.pop('pending_generation', None)
        return
    from app.requirement_language import current_user_evidence_reason
    if current_user_evidence_reason(message, message) or re.search(r'保存|采用|先别|暂不|不要(?:再)?规划|取消规划', message):
        raise ValueError('这句话没有继续原预览任务的授权。')
    if pending.get('kind') == 'formal_clarification':
        if not pending.get('run_id') or not pending.get('trip_version'):
            raise ValueError('规划任务绑定不完整。')
        if any((decision.candidate_command, decision.planning_draft, decision.creation)):
            raise ValueError('补充已有规划问题不能另建操作。')
    elif pending.get('kind') != 'candidate_adjustment':
        validate_command(CandidateCommand(action='generate', source_quote=pending['request']), pending['request'])
    elif not candidate_adjustment_requested(pending['request']):
        raise ValueError('原调整操作已不可继续。')
    envelope._continuation_request = pending['request']
    if decision.candidate_command is not None:
        if decision.candidate_command.action != 'generate':
            raise ValueError('续办只授权原任务预览，不能采用、删除或另行修改。')
        # The validated server task owns its source. Requiring the model to
        # echo the same authorization prose again adds a second, lossy gate.
        decision.candidate_command = decision.candidate_command.model_copy(
            update={'source_quote':pending['request']})


def candidate_preview_confirmed(message):
    """Agreeing to a discussed proposal requests its preview, never saving."""
    from app.requirement_language import current_user_evidence_reason
    if current_user_evidence_reason(message,message):
        return False
    text=message.strip().rstrip('。！!吧呀啊').strip()
    return bool(re.fullmatch(
        r'(?:好(?:的)?[，,\s]*)?(?:我)?(?:确定|确认)?(?:就)?(?:按|按照|照)'
        r'(?:这|这个|这份|上述|刚才的)(?:方案|安排|行程|计划)(?:来|做|执行|定下来|安排)?(?:了)?',text)
        or re.fullmatch(r'(?:我)?(?:确定|确认)(?:就)?(?:这个|这份)(?:方案|行程|安排)(?:了)?',text))


def candidate_adjustment_requested(message):
    """Literal changes to a displayed, unsaved proposal, never adoption."""
    from app.conversation_candidate.dialogue import refresh_unchanged_requested
    from app.requirement_language import current_user_evidence_reason
    if candidate_preview_confirmed(message):
        return True
    from app.assistant_capabilities import affirmative_action_source
    save_requested = any(affirmative_action_source(message, m[0], r'保存|采用')
        for m in re.finditer(r'保存|采用', message))
    if (current_user_evidence_reason(message,message) or save_requested or re.search(
        r'是否|会怎样|会如何|为什么|怎么|如何|什么|合适|够不够|好处|放弃|取消|先别|不要调整|不用调整',message)):
        return False
    if refresh_unchanged_requested(message): return True
    if requested_transport(message):
        return True
    from app.conversation_candidate.edit_scope import clauses, current_action
    patterns = (
        r'(?:上午|下午|晚上|傍晚)(?:都|就|先)?(?:留空|留白|空出来)',
        r'(?:每天|每日)[^，,。；;!?！？\n]{0,20}(?:玩|游玩|逛|安排|参观|景点|地点)',
        r'(?:我(?:更|还)?(?:想|希望|喜欢)|(?:这份|当前|这个|原来)(?:候选|行程|安排).{0,8}(?:改|调整)|(?:改成|调整为|改为))'
        r'[^。；;!?！？\n]{0,30}(?:轻松|紧凑|慢一点|慢一些|少走路|多休息|多玩|少玩|多逛|少逛|景点|地点)',
        r'(?:减少[一两二三123]站|少[一两二三123]站|不去|增加|添加|加上|再加|加一个|加一处|删掉|删除|去掉|换成|换回|替换|换一个|换一处|移到|挪到|改成公交|改为公交|改成自驾|改为自驾)',
    )
    return any(current_action(message, clause, match.start())
        and not re.search(r'不(?:再)?$', clause[:match.start()])
        for clause in clauses(message) for pattern in patterns for match in re.finditer(pattern, clause))


def candidate_result_requested(message):
    """Read the current candidate, including an explicit pending-adjustment handoff."""
    text=message.strip().rstrip('。.!！?？啊呀吧').strip()
    return bool(re.fullmatch(r'(?:那|那么)?(?:你|请|帮我|请你)?\s*(?:把|将)?\s*'
        r'(?:这份|当前|这个|调整后(?:的)?|修改后(?:的)?|更新后(?:的)?)?'
        r'(?:候选|行程|安排|方案)\s*(?:发我|发给我|给我|给我看|给我看看|展示给我|展示出来)',text)
        or re.fullmatch(r'(?:请|帮我|给我)?(?:看看|查看|展示)(?:这份|当前|调整后(?:的)?|修改后(?:的)?)?(?:候选|行程|安排|方案)',text))


def remember_candidate_adjustment(envelope, candidate, message, message_id, history=()):
    """Bind preview-only delegation to the exact server-read candidate version."""
    if candidate.saved or not candidate_adjustment_requested(message):
        return envelope
    from app.assistant_memory import server_memory
    memory=dict(server_memory(envelope))
    memory['pending_generation']={'kind':'candidate_adjustment','request':message,
        'message_id':str(message_id),'topic_id':envelope.topic_id,
        'draft_id':str(candidate.id),'draft_version':candidate.version}
    if candidate_preview_confirmed(message):
        # Earlier assistant prose is only a proposed choice of stops. It is
        # never evidence for POI identity, prices, reservations or save authority.
        recent=[turn for turn in history[-8:] if turn.get('status') not in {'failed','cancelled'}]
        latest=next((turn for turn in reversed(recent) if turn.get('assistant')),None)
        memory['pending_generation']['confirmed_discussion']={
            'assistant_turn_id':str(latest.get('id','')) if latest else '',
            'proposed_text':str(latest.get('assistant',''))[:6000] if latest else '',
            'user_changes':[turn['user'] for turn in recent if isinstance(turn.get('user'),str)
                and candidate_adjustment_requested(turn['user']) and not candidate_preview_confirmed(turn['user'])]}
    return envelope.model_copy(update={'conversation_memory':memory})


def candidate_adjustment_source(envelope, history, message):
    pending=envelope.conversation_memory.get('pending_generation') or {}
    quote=pending.get('request','')
    if (pending.get('kind')!='candidate_adjustment' or pending.get('topic_id')!=envelope.topic_id
        or not pending.get('draft_id') or type(pending.get('draft_version')) is not int
        or not candidate_adjustment_requested(quote)):
        return None
    if quote==message:
        return quote
    if envelope._continuation_request == quote:
        return quote
    if (candidate_result_requested(message) and any(turn.get('id')==pending.get('message_id')
        and turn.get('user')==quote for turn in history)):
        return quote
    return None


def remember_request(envelope, history, message, message_id):
    from app.assistant_memory import server_memory
    memory = dict(server_memory(envelope))
    if re.search(r"取消(?:规划|行程生成)|(?:先别|暂不|不要|不用)(?:再)?(?:规划|生成|安排)", message):
        memory.pop("pending_generation", None)
    elif not re.search(r"大致|先.{0,8}想想|几个方向|先聊|不用具体时间", message):
        try:
            validate_command(CandidateCommand(action="generate", source_quote=message), message)
        except ValueError:
            pass
        else:
            memory["pending_generation"] = {"request": message, "message_id": str(message_id), "topic_id": envelope.topic_id}
    return envelope.model_copy(update={"conversation_memory": memory})


def continuation_source(envelope, history, message):
    pending = envelope.conversation_memory.get("pending_generation") or {}
    quote = pending.get("request", "")
    if (not quote or quote == message or pending.get("topic_id") != envelope.topic_id
        or not any(turn.get("id") == pending.get("message_id") and turn.get("user") == quote for turn in history)):
        return None
    if re.search(r"(?:先别|暂不|不要|不用)(?:再)?(?:规划|生成|安排)|取消(?:规划|行程生成)", message):
        return None
    if envelope._continuation_request == quote:
        return quote
    # New outcome-backed tasks use semantic relation, not a date/keyword as
    # implicit permission. Legacy pending records retain their old behavior.
    if pending.get('blocker'):
        return None
    from app.assistant_memory import literal_conditions
    # A field answer continues only a real pending preview. Unrelated chat and
    # requests to save never inherit the historical action.
    if not literal_conditions(message) or re.search(r"保存|采用|放弃|如果|假如|假设|[?？]", message):
        return None
    validate_command(CandidateCommand(action="generate", source_quote=quote), quote)
    return quote


def generation_authorization(command, message, envelope, history):
    if command.action == "generate":
        adjustment=candidate_adjustment_source(envelope,history,message)
        if adjustment and command.source_quote in {adjustment,message}:
            return adjustment
        source = continuation_source(envelope, history, message)
        if source and command.source_quote in {source, message}:
            validate_command(command.model_copy(update={"source_quote":source}), source)
            return source
    validate_command(command, message)
    return message


def requested_transport(message):
    """Only a current affirmative mode request changes the stored mode."""
    from app.requirement_language import current_user_evidence_reason
    if current_user_evidence_reason(message,message) or re.search(r'如果|假如|是否|会怎样',message):
        return None
    from app.conversation_candidate.edit_scope import clauses, current_action
    choices={'walk':r'步行|走路','driving':r'自驾|开车|驾车','transit':r'公交|地铁|公共交通'}
    found=[mode for mode,words in choices.items() if any(
        current_action(message, clause, match.start())
        and not re.search(r'不(?:再)?$', clause[:match.start()])
        for clause in clauses(message) for match in re.finditer(
            r'(?:改成|改为|换成|选择|我们|我想|我要|就用|全程|坐|乘坐)(?:用|坐)?(?:'+words+r')', clause))]
    return found[0] if len(found)==1 else None
