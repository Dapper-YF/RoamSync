"""Small projections and clarification checks for the existing candidate turn."""
import re
from .edit_scope import editable_days

def edit_instruction(text):
    return bool(re.search(r'换成|替换|去掉|删掉|删除|减少.{0,4}[站处个]|第.{1,3}天.{0,10}(?:不要动|别动|不动|保持)', text))

def venue_mentioned(name,message):
    base=name.split('(')[0].split('（')[0]
    # 留园 must not match the ordinary phrase 保留园林.
    return bool(re.search(re.escape(base)+(r'(?!林)' if base.endswith('园') else ''),message))

def ambiguity_question(message, draft):
    from app.planning_continuation import candidate_adjustment_requested
    if not draft or not candidate_adjustment_requested(message): return None
    days=editable_days(message,{d.day_index for d in draft.plan.days})
    visits=[i for d in draft.plan.days if d.day_index in days for i in d.items if i.kind=='visit']
    named=[i for i in visits if venue_mentioned(i.name,message)]
    if len(visits)>1 and not named and re.search(r'换成|替换|换一个|减少.{0,3}[站处个]|删.{0,3}[站处个]',message):
        return '你想调整哪一站：'+ '、'.join(i.name for i in visits)+'？'+('也请告诉我想换成哪座园林，或让我推荐替代园林。' if re.search(r'换|替换',message) else '确定后我会更新候选；其他天保持不变。')
    return None

def evidence_question(message):
    return (bool(re.search(r'预算|住宿|少走路|步行',message)) and bool(re.search(r'核实|算进去|算进|够|证据',message))
        and not re.search(r'生成|改|调整|删|去掉|替换|安排|规划|保存|帮我查|搜索|联网|实时|最新',message))

def read_facts(view):
    return {'binding':{k:view.get(k) for k in ('draft_id','draft_version','prepared_id','prepared_hash','presentation_hash','stage')},
      'evidence_expires_at':view.get('evidence_expires_at'),'status_reason':view.get('status_reason'),
      'operation_executed_this_turn':False,'background_retry_available':False,'saved':False,
      'days':{day:[s['name'] for s in view['stops'] if s['day_date']==day] for day in sorted({s['day_date'] for s in view['stops']})},
      'requested_budget_fen':(view.get('constraints') or {}).get('total_budget_fen'),
      'estimated_items':[{'name':s['name'],'amount_fen':s.get('estimated_cost_fen'),'nature':s.get('cost_nature')} for s in view['stops']],
      'cost_scope':'Only the listed activity estimates. Generic planning allowances are NOT confirmed ticket prices. No hotel quotation or full meal/transport bill; requested hotel coverage is not a cost calculation or budget satisfaction.',
      'routes':view.get('routes',[]),'walking_scope':'Map estimates for inter-stop legs, not on-site walking measurements; venue walking, hotel access, all-day total and actual effort unverified.',
      'checks':view.get('constraint_checks',[])}


def refresh_unchanged_requested(message):
    return bool(re.search(r'重新生成|重新准备|重新核对|刷新',message) and '候选' in message and re.search(r'不变|不动|保持原样',message))


def candidate_status(view,now=None):
    from datetime import datetime,UTC
    if view.get('stage') not in {'ready','stale'}:return view
    deadline=view.get('evidence_expires_at')
    if not deadline:
        return {**view,'stage':'needs_review','status_reason':'这份旧候选没有证据有效期标记。内容保留，请要求重新生成候选、行程不变，以核对后再保存。'}
    try:expired=datetime.fromisoformat(deadline.replace('Z','+00:00')) <= (now or datetime.now(UTC))
    except (ValueError,TypeError):expired=True
    if expired:
        return {**view,'stage':'needs_review','status_reason':'路线证据已过有效期，候选内容仍保留。请要求重新生成候选、行程不变，核对后再保存。'}
    return view
