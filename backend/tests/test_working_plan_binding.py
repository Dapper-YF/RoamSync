"""A displayed candidate is an exact version, never a pointer to latest."""
import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.conversation_candidate.service import current_draft


def fixture_binding():
    identity = uuid4()
    draft = SimpleNamespace(id=identity, version=3, status='active')
    calls = []
    def get(owner, draft_id):
        calls.append((owner, draft_id))
        return draft
    port = SimpleNamespace(owner='owner', draft_repository=SimpleNamespace(get=get))
    action = {'kind': 'itinerary_candidate_v2', 'owner_id': 'owner', 'topic_id': 'topic',
              'presentation': {'draft_id': str(identity), 'draft_version': 3}}
    return port, action, draft, calls


def test_current_displayed_version_is_the_only_edit_base():
    port, action, draft, calls = fixture_binding()
    assert asyncio.run(current_draft(port, action, 'topic')) is draft
    assert calls == [('owner', draft.id)]


@pytest.mark.parametrize('change', ['newer', 'older', 'different_id', 'cancelled', 'missing_version', 'invalid_id'])
def test_changed_or_invalid_binding_never_silently_selects_latest(change):
    port, action, draft, _ = fixture_binding()
    if change == 'newer': draft.version = 4
    if change == 'older': draft.version = 2
    if change == 'different_id': draft.id = uuid4()
    if change == 'cancelled': draft.status = 'cancelled'
    if change == 'missing_version': action['presentation'].pop('draft_version')
    if change == 'invalid_id': action['presentation']['draft_id'] = 'invalid'
    with pytest.raises(ValueError, match='候选'):
        asyncio.run(current_draft(port, action, 'topic'))


@pytest.mark.parametrize('field', ['owner_id', 'topic_id'])
def test_foreign_context_does_not_load_a_draft(field):
    port, action, _, calls = fixture_binding()
    action[field] = 'other'
    assert asyncio.run(current_draft(port, action, 'topic')) is None
    assert calls == []


def test_deleted_draft_has_a_recoverable_binding_error():
    from app.drafts.repository import DraftError
    port, action, _, _ = fixture_binding()
    def missing(*args): raise DraftError('draft_not_found', 404)
    port.draft_repository.get = missing
    with pytest.raises(ValueError, match='候选'):
        asyncio.run(current_draft(port, action, 'topic'))


def test_binding_failure_is_persisted_without_calling_model_or_replacing_card():
    from copy import deepcopy
    from unittest.mock import AsyncMock
    from app.assistant_context import ContextEnvelope
    from app.assistant_turn import semantic_turn
    from app.config import Settings
    from app.conversation_candidate.binding import conditions_hash
    port, action, draft, _ = fixture_binding()
    draft.version += 1
    context = ContextEnvelope(topic_id='topic')
    action['conditions_hash'] = conditions_hash(context)
    original = deepcopy(action)
    row = SimpleNamespace(id=uuid4(), trip_id=None, latest_run_id=None,
                          messages=[], applied_actions={}, pending_action=action)
    # Lock conversation, read owner preferences, re-lock to publish failed turn.
    db = SimpleNamespace(scalar=AsyncMock(side_effect=[row, None, row]),
                         commit=AsyncMock(), rollback=AsyncMock())
    selector = AsyncMock(side_effect=AssertionError('stale candidate must not reach model'))
    result, _, _ = asyncio.run(semantic_turn(db, row.id, '第二天增加一处', uuid4(),
        context.model_dump(mode='json', exclude={'displayed_candidate'}), port, Settings(_env_file=None), selector))
    selector.assert_not_called()
    assert result.pending_action == original
    assert result.trip_id is None and result.latest_run_id is None
    turn = result.messages[-1]
    assert turn['execution_summary']['answer_status'] == 'failed'
    assert turn['read_tools']['write_result'] == {'status': 'not_applied', 'reason': 'candidate_binding_changed'}
    assert '本次未执行修改' in turn['assistant']


@pytest.mark.parametrize('change', ['none', 'version', 'draft', 'prepared', 'hash', 'absent', 'owner', 'topic'])
def test_browser_binding_cannot_select_another_publication(change):
    from app.assistant_context import DisplayedCandidate
    from app.conversation_candidate.service import check_displayed_candidate, CandidateBindingError
    port, action, _, _ = fixture_binding()
    action['presentation'].update(prepared_id=str(uuid4()), prepared_hash='a'*64, presentation_hash='b'*64)
    displayed = DisplayedCandidate.model_validate(action['presentation'])
    if change == 'version': action['presentation']['draft_version'] += 1
    if change == 'draft': action['presentation']['draft_id'] = str(uuid4())
    if change == 'prepared': action['presentation']['prepared_id'] = str(uuid4())
    if change == 'hash': action['presentation']['presentation_hash'] = 'c'*64
    if change == 'absent': displayed = None
    if change == 'owner': action['owner_id'] = 'other'
    if change == 'topic': action['topic_id'] = 'other'
    if change == 'none':
        check_displayed_candidate(action, displayed, port.owner, 'topic')
    else:
        with pytest.raises(CandidateBindingError):
            check_displayed_candidate(action, displayed, port.owner, 'topic')


def test_empty_and_removed_publication_and_context_restoration():
    from app.assistant_context import ContextEnvelope, DisplayedCandidate, restore_context
    from app.conversation_candidate.service import check_displayed_candidate, CandidateBindingError
    shown = DisplayedCandidate(draft_id=uuid4(), draft_version=1, prepared_id=uuid4(),
                              prepared_hash='a'*64, presentation_hash='b'*64)
    check_displayed_candidate(None, None, 'owner', 'topic')
    with pytest.raises(CandidateBindingError):
        check_displayed_candidate(None, shown, 'owner', 'topic')
    old = ContextEnvelope(topic_id='topic', displayed_candidate=shown)
    restored, _ = restore_context(ContextEnvelope(topic_id='topic'), [{'context':old.model_dump(mode='json')}])
    assert restored.displayed_candidate is None
