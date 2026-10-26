"""Continue a pending preview after field answers; never carry save authority."""
import re
from app.conversation_candidate.commands import CandidateCommand, validate_command


class PreviewNeedsInput(ValueError):
    pass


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
        source = continuation_source(envelope, history, message)
        if source and command.source_quote in {source, message}:
            validate_command(command.model_copy(update={"source_quote":source}), source)
            return source
    validate_command(command, message)
    return message
