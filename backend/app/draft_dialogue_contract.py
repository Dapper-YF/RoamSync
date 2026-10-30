"""Bounded read-only evidence for Draft explanations; no business authority."""
import re
from pydantic import BaseModel, ConfigDict, Field
from app.companion_answer_reliability import control_model_text, unsupported_advice


class ExplanationRejected(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class ExecutionExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    response_text: str = Field(min_length=1, max_length=3000)
    evidence_refs: list[str] = Field(min_length=1, max_length=24)


def execution_evidence(view):
    facts = {}
    for i, stop in enumerate(view.get("stops") or []):
        facts[f"place_{i}"] = {"text":stop["name"], "kind":"scheduled_place",
            "date":stop.get("day_date"), "selection_origin":stop.get("selection_origin")}
    for i, window in enumerate(view.get("windows") or []):
        facts[f"window_{i}"] = {"text":window["label"], "kind":"scheduled_window", "date":window.get("day_date")}
    for i, change in enumerate(view.get("change_summary") or []):
        facts[f"change_{i}"] = {"text":change, "kind":"actual_change"}
    for i, check in enumerate(view.get("constraint_checks") or []):
        facts[f"constraint_{i}"] = {"text":check.get("source_quote", ""), "kind":"constraint", "status":check.get("status")}
    # Routes are intentionally not prose facts: map travel does not establish walking burden.
    return {"facts":facts, "warnings":view.get("warnings") or [], "blockers":view.get("blockers") or [],
        "status":"preview_published", "saved":False, "city":view.get("city")}


def _validate_explanation(draft, outcome, message):
    facts = outcome["facts"]
    refs = set(draft.evidence_refs)
    if not refs or not refs <= facts.keys():
        raise ExplanationRejected("unknown_execution_evidence")
    text = draft.response_text
    slots = re.findall(r"\{\{([a-z_]+\d+)\}\}", text)
    if not slots or not set(slots) <= refs:
        raise ExplanationRejected("unbound_execution_fact")
    prose = re.sub(r"\{\{[a-z_]+\d+\}\}", "这个安排", text)
    if "{{" in prose or "}}" in prose:
        raise ExplanationRejected("invalid_execution_placeholder")
    # Hard values and operation receipts belong to server facts, never authored prose.
    checked_prose = re.sub(r"(?:不能|无法|不)保证", "尚未核实", prose)
    if re.search(r"\d|[一二三四五六七八九十百两]+(?:分钟|小时|公里|米|元)|已(?:经)?(?:保存|采用|创建)|保证|确保|全都满足|全部满足|路线更顺|更省力|步行更少", checked_prose):
        raise ExplanationRejected("unbound_execution_claim")
    controlled = control_model_text(prose, message)
    if controlled.text != prose or unsupported_advice(prose, message):
        raise ExplanationRejected("unsupported_execution_claim")
    # Named places must use server placeholders. Reject raw candidate names too.
    if any(f["text"] and f["text"] in prose for f in facts.values() if f["kind"] == "scheduled_place"):
        raise ExplanationRejected("unbound_execution_place")
    for slot in slots:
        text = text.replace("{{" + slot + "}}", facts[slot]["text"])
    return {"text":text, "refs":sorted(refs)}


def validate_explanation(draft, outcome, message):
    """Reject unsafe sentences without discarding independent grounded prose."""
    if not set(draft.evidence_refs) <= outcome['facts'].keys():
        raise ExplanationRejected('unknown_execution_evidence')
    kept, rejected = [], []
    for sentence in re.findall(r'[^。！？!?\n]+[。！？!?]*', draft.response_text):
        sentence = sentence.strip()
        if not sentence:
            continue
        # Historical assistant prose is not evidence for size, crowd, convenience or UI actions.
        if re.search(r'大园|小园|面积|规模|人流|人多|省脚|更轻松|要松|更从容|更省力|直接(?:删|调)|已经发布|已经生成|预览状态|未保存|不会自动保存', sentence):
            rejected.append('unsupported_execution_property')
            continue
        try:
            part = _validate_explanation(ExecutionExplanation(response_text=sentence,
                evidence_refs=draft.evidence_refs), outcome, message)
        except ExplanationRejected as exc:
            rejected.append(exc.code)
            continue
        kept.append(part['text'])
    if not kept:
        raise ExplanationRejected(rejected[0] if rejected else 'empty_execution_explanation')
    return {'text':'\n\n'.join(kept), 'refs':draft.evidence_refs,
        'rejected_codes':sorted(set(rejected))}
