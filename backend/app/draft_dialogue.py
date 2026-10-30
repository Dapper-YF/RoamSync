"""Best-effort reply completion after atomic candidate publication."""
from copy import deepcopy
from sqlalchemy import select
from app.database import AssistantSession
from app.assistant_memory import memory_prompt
from app.companion_provider import ModelCompanionProvider


async def complete_draft_reply(db, published, *, message_id, message, envelope, read_bundle=None):
    # Capture plain values before releasing the session. No model call under lock.
    session_id = published.id
    action = published.pending_action or {}
    view = action.get("presentation", {})
    binding = (view.get("prepared_id"), view.get("presentation_hash"))
    receipt = next(m for m in published.messages if m.get("id") == str(message_id))
    read_context = deepcopy(receipt.get("read_tools", {}))
    history = [{"user": m.get("user", ""), "assistant": m.get("assistant", "")}
               for m in published.messages if m.get("id") != str(message_id)]
    outcome = {key: view.get(key) for key in (
        "city", "stops", "windows", "routes", "constraint_checks", "warnings", "blockers", "change_summary")}
    from app.draft_dialogue_contract import execution_evidence
    outcome = execution_evidence(outcome)
    outcome["independent_reads"] = read_context
    failure = None
    try:
        answer = await ModelCompanionProvider().explain_execution(message=message,
            history=history, conditions=memory_prompt(envelope), outcome=outcome)
    except Exception as exc:
        from app.assistant_reliability import record_failure
        record_failure("draft_dialogue", exc)
        # Publication has committed. Failure here never retries or undoes it.
        failure = {"stage":"generation_or_validation", "code":getattr(exc,"code",type(exc).__name__)}
        answer = None
    try:
        fresh = await db.scalar(select(AssistantSession).where(AssistantSession.id == session_id)
            .with_for_update().execution_options(populate_existing=True))
        current = ((fresh.pending_action or {}).get("presentation", {}) if fresh else {})
        if (not fresh or (current.get("prepared_id"), current.get("presentation_hash")) != binding
                or not fresh.messages or fresh.messages[-1].get("id") != str(message_id)):
            import logging
            logging.getLogger(__name__).warning("draft_dialogue_delivery_conflict message_id=%s", message_id)
            await db.commit()
            return fresh or published
        if failure:
            fresh.messages = [{**m, "dialogue_status":"failed", "dialogue_failure":failure}
                if m.get("id") == str(message_id) else m for m in fresh.messages]
            await db.commit()
            return fresh
        fresh.messages = [{**m, "assistant": answer["text"] + ("\n\n" + read_bundle["assistant"] if read_bundle else ""), "dialogue_status": "complete",
            "dialogue_evidence": {"prepared_id":binding[0], "presentation_hash":binding[1],
                "refs":answer["refs"], "attempts":answer.get("attempts",1), "rejected_codes":answer.get("rejected_codes",[])}}
            if m.get("id") == str(message_id) else m for m in fresh.messages]
        await db.commit()
        return fresh
    except Exception as exc:
        from app.assistant_reliability import record_failure
        record_failure("draft_dialogue_persistence", exc, str(message_id))
        await db.rollback()
        await db.refresh(published)
        return published
