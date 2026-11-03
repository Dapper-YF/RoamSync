from copy import deepcopy
from app.assistant_selection_repair import representation_repair
from app.assistant_context import ContextEnvelope


def test_read_diagnostic_recovery_never_changes_scope_or_authority():
    raw={'intent':'lookup','read_tasks':[{'source_quote':'介绍这座园林',
        'capabilities':[],'reason_code':'stable_knowledge'}]}
    original=deepcopy(raw)
    errors=[{'type':'extra_forbidden','loc':('read_tasks',0,'reason_code')}]
    repaired=representation_repair(raw,errors,'介绍这座园林',ContextEnvelope())
    assert repaired[0]=={'intent':'lookup','read_tasks':[{'source_quote':'介绍这座园林','capabilities':[]}]}
    assert raw==original
    assert representation_repair({**raw,'candidate_command':{'action':'adopt'}},errors,'',ContextEnvelope()) is None
    assert representation_repair(raw,[*errors,{'type':'extra_forbidden','loc':('read_tasks',0,'place_id')}],'',ContextEnvelope()) is None
