"""Continue a pending preview after field answers; never carry save authority."""
import re
from app.conversation_candidate.commands import CandidateCommand, validate_command


class PreviewNeedsInput(ValueError):
    pass


def candidate_adjustment_requested(message):
    """Literal changes to a displayed, unsaved proposal, never adoption."""
    from app.requirement_language import current_user_evidence_reason
    if (current_user_evidence_reason(message,message) or re.search(
        r'[?？]|是否|会怎样|会如何|能不能|为什么|怎么|如何|什么|吗|合适|够不够|好处|保存|采用|放弃|取消|先别|不要调整|不用调整',message)):
        return False
    quantity=re.search(r'(?:每天|每日)[^，,。；;!?！？\n]{0,20}(?:玩|游玩|逛|安排|参观|景点|地点)',message)
    preference=re.search(r'(?:我(?:更|还)?(?:想|希望|喜欢)|(?:这份|当前|这个|原来)(?:候选|行程|安排).{0,8}(?:改|调整)|(?:改成|调整为|改为))'
        r'[^。；;!?！？\n]{0,30}(?:轻松|紧凑|慢一点|慢一些|少走路|多休息|多玩|少玩|多逛|少逛|景点|地点)',message)
    return bool(quantity or preference)


def candidate_result_requested(message):
    """Read the current candidate, including an explicit pending-adjustment handoff."""
    text=message.strip().rstrip('。.!！?？啊呀吧').strip()
    return bool(re.fullmatch(r'(?:那|那么)?(?:你|请|帮我|请你)?\s*(?:把|将)?\s*'
        r'(?:这份|当前|这个|调整后(?:的)?|修改后(?:的)?|更新后(?:的)?)?'
        r'(?:候选|行程|安排|方案)\s*(?:发我|发给我|给我|给我看|给我看看|展示给我|展示出来)',text)
        or re.fullmatch(r'(?:请|帮我|给我)?(?:看看|查看|展示)(?:这份|当前|调整后(?:的)?|修改后(?:的)?)?(?:候选|行程|安排|方案)',text))


def remember_candidate_adjustment(envelope, candidate, message, message_id):
    """Bind preview-only delegation to the exact server-read candidate version."""
    if candidate.saved or not candidate_adjustment_requested(message):
        return envelope
    from app.assistant_memory import server_memory
    memory=dict(server_memory(envelope))
    memory['pending_generation']={'kind':'candidate_adjustment','request':message,
        'message_id':str(message_id),'topic_id':envelope.topic_id,
        'draft_id':str(candidate.id),'draft_version':candidate.version}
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
