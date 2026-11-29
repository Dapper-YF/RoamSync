from copy import deepcopy
from uuid import uuid4
from app.requirements import add_requirement,project_requirements,revoke_requirement

SCOPE={'kind':'draft','draft_id':str(uuid4()),'city':'扬州'}

def legacy():
    first=add_requirement([],text='下午何园',scope=SCOPE,source_ref='draft:root')
    second=deepcopy(first[0]);second['id']='req_duplicate';second['source']['ref']='draft-run:second'
    return [*first,second]

def projected(records,day=1):
    return project_requirements(records,draft_id=SCOPE['draft_id'],city='扬州',day_index=day)

def test_repeated_capture_has_one_current_statement_and_preserves_source_history():
    records=add_requirement(legacy(),text='下午何园',scope=SCOPE,source_ref='draft-run:third')
    assert len(records)==3 and len(projected(records))==1
    assert all(r['status']=='superseded' for r in records[:2])
    assert set(records[-1]['supersedes'])=={r['id'] for r in records[:2]}

def test_legacy_projection_does_not_rewrite_sources_or_status():
    records=legacy();before=deepcopy(records)
    assert [r['id'] for r in projected(records)]==['req_duplicate']
    assert records==before

def test_revoking_visible_duplicate_does_not_resurrect_an_older_copy():
    records=revoke_requirement(legacy(),'req_duplicate')
    assert not projected(records) and all(r['status']=='revoked' for r in records)

def test_day_revocation_blocks_all_exact_copies_only_on_that_day():
    scope={**SCOPE,'kind':'day','day_index':2}
    records=revoke_requirement(legacy(),'req_duplicate',scope=scope)
    assert not projected(records,2) and len(projected(records,1))==1

def test_similar_words_other_strength_or_other_scope_stay_separate():
    records=legacy()
    for text,scope,strength in [('下午逛何园',SCOPE,'soft'),('下午何园',SCOPE,'hard'),
        ('下午何园',{**SCOPE,'kind':'day','day_index':1},'soft')]:
        records=add_requirement(records,text=text,scope=scope,strength=strength,source_ref=text+strength+str(scope))
    assert len(projected(records))==4
