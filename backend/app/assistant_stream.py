"""Request-local public output streaming. Never read provider thinking deltas."""
import asyncio
import json
import logging
from contextvars import ContextVar
from copy import deepcopy
from contextlib import asynccontextmanager
from time import monotonic, time


stream_sink: ContextVar = ContextVar("assistant_stream_sink", default=None)
running_turns = {}
public_turn: ContextVar = ContextVar("assistant_public_turn", default=None)

# Explicit public projection. Diagnostic names/payloads are never copied to UI.
PUBLIC_STAGES = {
    "candidate_read": ("正在查看当前候选…", "已读取当前候选"),
    "candidate_prepare": ("正在准备候选调整…", "候选准备已结束"),
    "candidate_checks": ("正在检查候选…", "候选检查已完成"),
    "route": ("正在核对地点间路线…", "地点间路线查询已结束"),
    "web": ("正在搜索相关资料…", "资料搜索已结束"),
    "web_extract": ("正在读取相关页面…", "页面读取已结束"),
    "poi_research": ("正在查询地点与相关资料…", "地点资料查询已结束"),
    "candidate_answer": ("正在整理候选结果说明…", "候选结果说明已生成"),
    "candidate_published": ("正在提交候选…", "候选已提交，尚未正式保存"),
}


def record_timing(event, **fields):
    turn = public_turn.get()
    if turn:
        logging.getLogger(__name__).info('assistant_stream_timing %s', json.dumps({
            'correlation_id':turn['message_id'], 'event':event,
            'elapsed_ms':round((monotonic()-turn['started'])*1000), 'epoch_ms':round(time()*1000), **fields}))


def progress(stage, state, *, blockers=None):
    if stage not in PUBLIC_STAGES or state not in {"running", "completed", "failed", "cancelled", "timed_out"}:
        return
    message = PUBLIC_STAGES[stage][state == "completed"] if state in {"running", "completed"} else {
        "failed": "这一步未能完成", "cancelled": "已停止处理", "timed_out": "这一步处理超时"}[state]
    if stage == "candidate_checks" and state == "completed" and blockers is not None:
        message = "候选检查已完成，仍有条件需要确认" if blockers else "候选检查已完成，未发现阻断项"
    emit("status", stage=stage, state=state, message=message)


@asynccontextmanager
async def public_work(stage):
    progress(stage, "running")
    try:
        yield
    except asyncio.CancelledError:
        progress(stage, "cancelled")
        raise
    except TimeoutError:
        progress(stage, "timed_out")
        raise
    except Exception:
        progress(stage, "failed")
        raise
    else:
        progress(stage, "completed")


def public_steps(terminal=None):
    turn = public_turn.get()
    steps = deepcopy(turn["steps"]) if turn else []
    if terminal:
        for step in steps:
            if step["state"] == "running":
                # A terminal reply does not prove an unfinished tool succeeded.
                step.update(state="failed" if terminal == "completed" else terminal,
                    message={"cancelled":"已停止处理", "failed":"这一步未能完成",
                    "timed_out":"这一步处理超时"}.get(terminal, "未取得这一步的完成结果"))
    return steps


def committed_session(row, phase):
    """Only call after commit; detach JSON from the mutable ORM identity map."""
    if stream_sink.get() is None:
        return
    turn = public_turn.get()
    if turn and (str(row.id) != turn['session_id'] or not row.messages
                 or row.messages[-1].get('id') != turn['message_id']):
        return
    if phase == 'answer' and row.messages and row.messages[-1].get('dialogue_status') == 'pending':
        return
    from app.assistant_service import session_response
    emit("session_update", phase=phase, session=deepcopy(session_response(row)))


async def cancel_turn(session_id, message_id):
    task = running_turns.get((session_id, message_id))
    if task is None or task.done():
        return "finished"
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    return "cancelled"


def emit(kind: str, **payload):
    sink = stream_sink.get()
    if sink is not None:
        sink({"type": kind, **payload})


class PublicJsonStream:
    """Decode only top-level public string fields, including split JSON escapes.

    Nested suggestion text, IDs and provider reasoning are never UI deltas.
    A prefix is NOT a final Companion result. Only explicitly eligible callers
    enable locally screened, revocable previews; other callers measure timing.
    """
    def __init__(self, request="", preview=False):
        self.depth = 0
        self.in_string = False
        self.escaped = False
        self.expect_key = False
        self.key = None
        self.is_key = False
        self.raw = ""
        self.decoded = ""
        self.request = request
        self.emitted = {"analysis_summary": 0, "response_text": 0}
        self.first_body = False
        from app.companion_preview import PreviewSentences
        self.preview = PreviewSentences(request, emit) if preview else None

    def feed(self, content):
        updates = {}
        for char in content:
            if self.in_string:
                if char == '"' and not self.escaped:
                    self.in_string = False
                    if self.is_key:
                        try:
                            self.key = json.loads('"' + self.raw + '"')
                        except ValueError:
                            self.key = None
                        self.expect_key = False
                    continue
                self.raw += char
                self.escaped = char == "\\" and not self.escaped
                if not self.is_key and self.depth == 1 and self.key in {"analysis_summary", "response_text"}:
                    try:
                        decoded = json.loads('"' + self.raw + '"')
                    except ValueError:
                        continue
                    # Avoid emitting a high surrogate before its paired low surrogate.
                    if decoded and 0xD800 <= ord(decoded[-1]) <= 0xDBFF:
                        continue
                    if decoded.startswith(self.decoded):
                        delta = decoded[len(self.decoded):]
                        if delta:
                            updates[self.key] = updates.get(self.key, "") + delta
                    self.decoded = decoded
            elif char == '"':
                self.in_string = True
                self.is_key = self.depth == 1 and self.expect_key
                self.raw = self.decoded = ""
                self.escaped = False
            elif char in "{[":
                self.depth += 1
                if self.depth == 1:
                    self.expect_key = True
            elif char in "}]":
                self.depth -= 1
            elif char == "," and self.depth == 1:
                self.expect_key = True
                self.key = None
        for key, delta in updates.items():
            limit = 600 if key == "analysis_summary" else 3000
            delta = delta[:max(0, limit - self.emitted[key])]
            self.emitted[key] += len(delta)
            if key == "response_text" and not self.first_body:
                self.first_body = True
                from app.assistant_reliability import active_turn
                turn = active_turn.get()
                if turn:
                    turn.record("model_body_first", "observed", release="revocable_preview" if self.preview else "withheld_full_validation")
            if key == 'response_text' and self.preview:
                self.preview.feed(delta)


async def session_events(operation, db, *, correlation_id=None, session_id=None, message="", context=None):
    """Keep the session lock/idempotency contract and cancel cleanly on disconnect."""
    queue = asyncio.Queue(maxsize=2048)
    visible = []
    state = {"steps": [], "started": monotonic(), "session_id":session_id, "message_id":correlation_id, "preview_closed":False}

    def receive(event):
        kind = event["type"]
        # Model/renderer output is provisional until the existing full validation
        # and commit boundary. Never replay it as a fabricated model stream.
        if kind in {"answer_delta", "analysis_delta"}:
            return
        if kind == 'preview' and state['preview_closed']:
            return
        if kind == 'preview_end' or kind == 'session_update' and event.get('phase') == 'answer':
            state['preview_closed'] = True
        if kind == "reset":
            visible.clear()
        if kind == "status" and event.get("stage") in PUBLIC_STAGES:
            step = {k:event[k] for k in ("stage", "state", "message")}
            step["elapsed_ms"] = round((monotonic() - state["started"]) * 1000)
            state["steps"] = [s for s in state["steps"] if s["stage"] != step["stage"]][-7:] + [step]
        record_timing(kind, phase=event.get('phase'), stage=event.get('stage'), state=event.get('state'))
        queue.put_nowait(event)

    async def save_interrupted():
        if not session_id:
            return None
        import uuid
        from sqlalchemy import select
        from app.database import AssistantSession
        from app.assistant_service import session_response
        await db.rollback()
        row = await db.scalar(select(AssistantSession).where(AssistantSession.id == uuid.UUID(session_id))
            .with_for_update().execution_options(populate_existing=True))
        if row is None:
            return None
        # A committed completion wins Stop. A committed candidate with an
        # unfinished explanation is different: finish only its dialogue state.
        pending = next((m for m in row.messages if m.get("id") == correlation_id and m.get("dialogue_status") == "pending"), None)
        if pending:
            row.messages = [{**m, "dialogue_status":"cancelled", "status":"cancelled",
                "assistant":"候选已提交，尚未正式保存；结果说明已停止。", "public_progress":public_steps("cancelled")}
                if m.get("id") == correlation_id else m for m in row.messages]
            await db.commit()
        if not any(m.get("id") == correlation_id for m in row.messages):
            row.messages = [*row.messages, {"id": correlation_id, "user": message,
                "assistant": "回答已停止。", "status": "cancelled", "public_progress":public_steps("cancelled"),
                "context": context.model_dump(mode="json") if context else {"version":"assistant-context-v1", "topic_id":"legacy"}}]
            await db.commit()
        return session_response(row)

    async def run():
        token = stream_sink.set(receive)
        public_token = public_turn.set(state)
        try:
            record_timing('request_start')
            session = await operation()
            record_timing('done')
            await queue.put({"type": "done", "session": session})
        except asyncio.CancelledError:
            receive({'type':'preview_end','state':'interrupted'})
            try:
                saved = await save_interrupted()
                if saved:
                    await queue.put({"type": "done", "session": saved})
                else:
                    await queue.put({"type": "error", "message": "已停止生成。", "code": "cancelled"})
            except Exception:
                logging.getLogger(__name__).warning("Interrupted turn state could not be saved")
                await queue.put({"type":"error", "message":"处理已停止，但当前状态未能确认，请重新读取对话。", "code":"state_unavailable"})
        except Exception as exc:
            receive({'type':'preview_end','state':'rejected'})
            from app.assistant_reliability import record_failure
            record_failure("stream", exc, correlation_id)
            logging.getLogger(__name__).warning("Assistant streaming request failed: %s", type(exc).__name__)
            try:
                await db.rollback()
            except Exception as rollback_error:
                # A lost DB connection must not leave the browser receiving
                # keep-alives forever after the request task has already failed.
                logging.getLogger(__name__).warning(
                    "Assistant streaming rollback failed: %s", type(rollback_error).__name__)
            # No raw exception or provider payload in the browser.
            conflict = getattr(exc, "status_code", None) == 409
            detail = getattr(exc, "detail", None)
            public_message = detail.get("message", "") if isinstance(detail, dict) else ""
            conversation_changed = isinstance(public_message, str) and public_message.startswith("对话已有新的决定")
            await queue.put({"type": "error", "message": "对话刚刚有了新消息，请重新读取当前状态后再发送。" if conversation_changed else "这份安排刚刚有了新修改。本次没有覆盖它，请刷新并核对后再试。" if conflict else "这次回答未能完成，请重试。",
                "code": "conversation_changed" if conversation_changed else "state_conflict" if conflict else "request_failed", "correlation_id": correlation_id})
        finally:
            stream_sink.reset(token)
            public_turn.reset(public_token)

    key = (session_id, correlation_id)
    if session_id:
        previous = running_turns.get(key)
        if previous and not previous.done():
            raise ValueError("This turn is already running")
    task = asyncio.create_task(run())
    if session_id:
        running_turns[key] = task
    try:
        yield 'data: ' + json.dumps({'type':'status','message':'正在读取问题与相关行程…',
            'message_id':correlation_id,'session_id':session_id},ensure_ascii=False) + '\n\n'
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=15)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue
            if event["type"] == "answer_delta":
                visible.append(event["delta"])
            yield "data: " + json.dumps({**event, 'message_id':correlation_id,'session_id':session_id}, ensure_ascii=False) + "\n\n"
            if event["type"] in {"done", "error"}:
                break
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        if running_turns.get(key) is task:
            running_turns.pop(key, None)
