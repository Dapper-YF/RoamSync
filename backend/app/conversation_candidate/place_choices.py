"""Verified provider alternatives requiring an explicit user identity choice."""
import re

from app.planning_continuation import PreviewNeedsInput


class PlaceChoiceRequired(PreviewNeedsInput):
    def __init__(self, query, choices, request):
        self.query = query
        self.choices = choices
        self.request = request
        options = '\n'.join(f'{i}. {place.name}（{place.district or place.city}，{place.address or "暂无街道地址"}）'
                            for i, place in enumerate(choices[:5], 1))
        super().__init__(f'「{query}」有几个匹配，你想去哪个？\n{options}\n可以回复序号或街道名称，我会接着排行程。')


def named_address_choice(query, candidates, history, message):
    """A newer mention supersedes a prior branch selection, including a refusal."""
    from app.requirement_language import current_user_evidence_reason
    for turn in [message, *(entry.get('user', '') for entry in reversed(history))]:
        if query not in turn:
            continue
        pattern = re.escape(query) + r'(?:就)?选([\u4e00-\u9fff\d]{2,25}?)(?:的)?(?:那家|那个|那处)'
        clauses = [c.strip() for c in re.split(r'[，,。；;！!\n]', turn) if query in c]
        match = re.fullmatch(pattern, clauses[0]) if len(clauses) == 1 else None
        if match and not current_user_evidence_reason(turn, match[0]):
            choices = {key:p for key,p in candidates.items() if match[1] in (p.district or '') + (p.address or '')}
            if len(choices) == 1:
                return choices
        break
    return candidates


def bound_place_choice(history, reply, binding):
    """A UI identity choice belongs only to the latest server-owned question."""
    if not binding or not history:
        return None
    last = history[-1]
    if (str(last.get('id')) != str(binding.question_message_id)
        or (last.get('task_outcome') or {}).get('code') != 'PlaceChoiceRequired'):
        return None
    matches = [card['place'] for card in last.get('place_cards', [])
               if card.get('selection_question') == reply
               and str(card.get('place', {}).get('place_id')) == str(binding.place_id)]
    return matches[0] if len(matches) == 1 else None


def selected_place_ref(query, city, history, reply, binding=None):
    """Resolve a direct reply only against this question's ordered cards."""
    if not history:
        return None
    last = history[-1]
    outcome = last.get('task_outcome') or {}
    if outcome.get('code') != 'PlaceChoiceRequired' or f'「{query}」' not in outcome.get('detail', ''):
        return None
    places = [card['place'] for card in last.get('place_cards', []) if card.get('selection_question')]
    if not places or any(p.get('city', '').removesuffix('市') != city.removesuffix('市') for p in places):
        return None
    if binding is not None:
        return bound_place_choice(history, reply, binding)
    match = re.fullmatch(r'\s*(?:(?:对|好|好的|是的)[，,、\s]*)?(?:我)?(?:就)?(?:选(?:择)?|要去|去|是)?'
                         r'([^。，,、！？?!\n]+?)(?:吧|。|！|!)?\s*', reply)
    if not match:
        return None
    choice = match[1].strip()
    number = re.fullmatch(r'第?([1-5一二三四五])(?:个|处|家|项)?', choice)
    if number:
        from app.travel_language import chinese_number
        index = chinese_number(number[1]) - 1
        return places[index] if 0 <= index < len(places) and outcome.get('detail') in last.get('assistant','') else None
    address = re.sub(r'(?:的)?(?:那个|那家|那处|那边)$', '', choice)
    if len(address) < 2:
        return None
    matches = [p for p in places if address in (p.get('district') or '') + (p.get('address') or '')
               or address == p.get('name')]
    return matches[0] if len(matches) == 1 else None


def confirmed_choice_reply(previous, reply, view):
    if not previous:
        return None
    question = (previous.get('context', {}).get('conversation_memory', {}).get('pending_generation') or {}).get('place_question')
    if not question:
        return None
    selected = selected_place_ref(question['query'], question['city'], [previous], reply)
    if selected:
        for stop in view.get('stops', []):
            if stop.get('place_ref', {}).get('place_id') == selected['place_id']:
                from .presentation import candidate_reply
                return f"已选{stop['name']}（{stop['address']}）。" + candidate_reply(view)
    return None


def remember_place_question(envelope, history, message, decision, question):
    """Keep the interrupted preview proposal alongside its server-owned blocker."""
    from .sources import source_registry
    pending = envelope.conversation_memory.get('pending_generation')
    command = decision.candidate_command
    if (not pending or pending.get('draft_id') or not command or command.action != 'generate'
        or not command.plan or not question.choices or decision.read_tasks):
        return
    registry = source_registry(history, message)
    if not all(ref in registry for ref in command.source_refs.values()):
        return
    # Several requested venues can each need disambiguation. Retain the
    # previous answer only along the same bound sequence of questions.
    previous = pending.get('place_question') or {}
    resolved = {}
    if previous and envelope._continuation_request == pending.get('request'):
        answer = selected_place_ref(previous['query'], previous['city'], history, message, envelope.place_choice)
        if answer:
            resolved = {**previous.get('resolved', {}), previous['query']:answer['place_id']}
    pending['place_question'] = {'query':question.query, 'city':question.choices[0].city, 'resolved':resolved,
                                 'command':command.model_dump(mode='json'),
                                 'spans':{ref:registry[ref] for ref in command.source_refs.values()}}


def resume_place_question(envelope, history, message):
    """An unambiguous answer resumes only the blocked preview through normal validation."""
    from app.planning_continuation import resumable_request
    from app.assistant_capabilities import CapabilityDecision
    from .commands import CandidateCommand
    from .sources import source_registry
    pending = resumable_request(envelope, history)
    if not pending or pending.get('draft_id') or pending['blocker'].get('code') != 'PlaceChoiceRequired':
        return None
    saved = pending.get('place_question')
    if not saved or not selected_place_ref(saved['query'], saved['city'], history, message, envelope.place_choice):
        return None
    if str(history[-1].get('id')) != pending['blocker'].get('message_id'):
        return None
    registry = source_registry(history, message)
    if any(registry.get(ref) != quote for ref, quote in saved['spans'].items()):
        return None
    command = CandidateCommand.model_validate(saved['command'])
    if command.action != 'generate' or not command.plan:
        return None
    return CapabilityDecision(intent='create', reason_code='explicit_write', city=saved['city'].removesuffix('市'),
        candidate_command=command.model_copy(update={'source_quote':pending['request']}),
        task_followup='resume', pending_request_id=pending['message_id'], followup_quote=message)
