"""Bind measured inter-stop limits separately from desired physical effort."""
import re
from .commands import literal_minutes
from app.travel_language import chinese_number
from app.requirement_language import current_user_evidence_reason
from app.planning_continuation import PreviewNeedsInput


def bind_walking_limit(plan, source):
    clauses=[]
    for clause in re.split(r'[，,。；;!?！？\n]',source):
        if not re.search(r'步行|走路',clause) or current_user_evidence_reason(source,clause):
            continue
        normalized=re.sub(r'([零一二三四五六七八九十百两]+)(?=分钟)',lambda m:str(chinese_number(m[1])),clause)
        if literal_minutes(normalized)==[plan.schedule_constraints.max_walking_minutes]:
            clauses.append(clause)
    if not clauses:
        raise PreviewNeedsInput('这份建议里的步行上限没有对应你的明确要求，请确认是否需要限制步行时间。')
    result=plan.model_copy(deep=True)
    # 尽量 is an effort preference, not a verified physical maximum. The raw
    # condition stays in draft.requirements and the answer's evidence boundary.
    if all(re.search(r'尽量|最好|希望',c) for c in clauses):
        result.schedule_constraints.max_walking_minutes=None
        return result
    hard=[c for c in clauses if not re.search(r'尽量|最好|希望',c)]
    scopes={('continuous' if '连续' in c else 'all_day' if re.search(r'全天|一天|每天|每日',c)
             else 'inter_activity' if re.search(r'景点间|地点间|景点之间|地点之间|两站之间',c) else None) for c in hard}
    if scopes!={plan.schedule_constraints.walking_scope}:
        raise PreviewNeedsInput('这个步行上限是指两处地点之间、连续一次，还是一天合计？景区内部的步行量目前无法核实。')
    # Unsupported continuous/all-day limits remain in the draft and are blocked
    # from adoption by preparation; a readable preview does not certify them.
    return result
