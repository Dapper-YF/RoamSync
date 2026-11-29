"""Verified provider alternatives requiring an explicit user identity choice."""
import re

from app.planning_continuation import PreviewNeedsInput


def dialogue_history(history):
    # Selected-place reads append an ephemeral card-only observation for the
    # model. It is not a user turn or a newer identity question.
    return [turn for turn in history
            if not (turn.keys() == {'user', 'place_cards'} and not turn['user'])]


class PlaceChoiceRequired(PreviewNeedsInput):
    def __init__(self, query, choices, request):
        self.query = query
        self.choices = choices
        self.request = request
        options = []
        for index, place in enumerate(choices, 1):
            area = place.district or place.city
            address = place.address or '暂无街道地址'
            description = '，'.join(dict.fromkeys(part for part in (area, address) if part))
            options.append(f'{index}. {place.name}（{description}）')
        prompt = ('找到一个匹配，请确认是不是你想去的地点？' if len(choices) == 1
                  else f'找到{len(choices)}个匹配，你想去哪个？')
        guidance = '可以回复序号或街道名称，我会接着排行程。'
        if len(choices) > 1:
            guidance = '可以选择下方选项，或回复序号或可区分的地址。名称和地址相同时，可以先查看地图核对位置。'
        super().__init__('\n'.join([f'「{query}」{prompt}', *options, guidance]))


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
    history = dialogue_history(history)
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
    history = dialogue_history(history)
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
    from app.travel_language import CALENDAR_NUMBER, chinese_number
    number = re.fullmatch(rf'第?({CALENDAR_NUMBER})(?:个|处|家|项)?', choice)
    if number:
        index = chinese_number(number[1]) - 1
        detail = outcome.get('detail', '')
        # Older questions displayed only five numbered lines, though some
        # stored more cards. Newly displayed numbers must appear in the reply.
        displayed = index < 5 or re.search(rf'(?m)^{index + 1}\. ', detail)
        return places[index] if 0 <= index < len(places) and displayed and detail in last.get('assistant','') else None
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


def remember_place_question(envelope, history, message, decision, question, *, message_id=None, candidate=None):
    """Keep the interrupted preview proposal alongside its server-owned blocker."""
    from .sources import source_registry
    pending = envelope.conversation_memory.get('pending_generation')
    command = decision.candidate_command
    if (not pending or not _same_preview(pending, candidate) or not command
        or not (command.action == 'generate' and command.plan or candidate is not None and command.action == 'modify' and command.patches)
        or not question.choices or decision.read_tasks):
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
    turns = [*history[-8:], {'id':message_id, 'user':message}]
    origins = {}
    for ref in command.source_refs.values():
        match = re.fullmatch(r'user_(\d+)(?:_span_\d+)?', ref)
        if match and int(match[1]) < len(turns):
            origin = turns[int(match[1])]
            if origin.get('id'):
                origins[ref] = {'message_id':str(origin['id']), 'text':origin.get('user','')}
    pending['place_question'] = {'query':question.query, 'city':question.choices[0].city, 'resolved':resolved,
                                 'command':command.model_dump(mode='json'),
                                 'spans':{ref:registry[ref] for ref in command.source_refs.values()},
                                 'source_turns':origins}


def _same_preview(pending, candidate):
    if candidate is None:
        return not pending.get('draft_id')
    return (pending.get('kind') == 'candidate_adjustment' and not candidate.saved
        and pending.get('draft_id') == str(candidate.id) and pending.get('draft_version') == candidate.version)


def resume_place_question(envelope, history, message, candidate=None):
    """An unambiguous answer resumes only the blocked preview through normal validation."""
    from app.planning_continuation import resumable_request
    from app.assistant_capabilities import CapabilityDecision
    from .commands import CandidateCommand
    from .sources import source_registry
    pending = resumable_request(envelope, history)
    if not pending or not _same_preview(pending, candidate) or pending['blocker'].get('code') != 'PlaceChoiceRequired':
        return None
    saved = pending.get('place_question')
    if not saved or not selected_place_ref(saved['query'], saved['city'], history, message, envelope.place_choice):
        return None
    turns = dialogue_history(history)
    if not turns or str(turns[-1].get('id')) != pending['blocker'].get('message_id'):
        return None
    registry = source_registry(history, message)
    command = CandidateCommand.model_validate(saved['command'])
    remapped = {}
    for ref, quote in saved['spans'].items():
        origin = saved.get('source_turns', {}).get(ref)
        if origin:
            # Scope restoration may shorten history (or the eight-turn prompt
            # window may slide). Positional wire refs are not durable IDs.
            # Rebase only to the exact original server message and unchanged
            # literal span, never an equal quote from a different user turn.
            index = next((i for i,t in enumerate(history[-8:])
                if str(t.get('id')) == origin['message_id'] and t.get('user') == origin['text']), None)
            match = re.fullmatch(r'user_\d+(_span_\d+)?', ref)
            if index is None or not match:
                return None
            current_ref = f'user_{index}' + (match[1] or '')
        else:
            current_ref = ref  # Compatibility for existing persisted questions.
        if registry.get(current_ref) != quote:
            return None
        remapped[ref] = current_ref
    command = command.model_copy(update={'source_refs':{
        item:remapped[ref] for item,ref in command.source_refs.items()}})
    if not (command.action == 'generate' and command.plan or candidate is not None and command.action == 'modify' and command.patches):
        return None
    if command.action == 'modify':
        return CapabilityDecision(intent='modify', reason_code='explicit_write', city=saved['city'].removesuffix('市'),
            candidate_command=command, task_followup='resume', pending_request_id=pending['message_id'], followup_quote=message)
    return CapabilityDecision(intent='modify' if candidate is not None else 'create', reason_code='explicit_write', city=saved['city'].removesuffix('市'),
        candidate_command=command.model_copy(update={'source_quote':pending['request']}),
        task_followup='resume', pending_request_id=pending['message_id'], followup_quote=message)
