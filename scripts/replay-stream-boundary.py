"""Read-only deterministic boundary probes; no model/network/database writes."""
import json
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from app.companion_contracts import CompanionDraft
from app.companion_answer_reliability import control_model_text, unsupported_advice
from app.companion_grounding import validate_provided_refs
from app.answer_presentation import display_text

records=json.loads((ROOT/'artifacts/media-delivery-20261101/live-model-records-private.json').read_text(encoding='utf8'))
out={}
for index,label,request in [(8,'recorded_natural','最近很累，想放松一下'),(1,'recorded_media','看看艺圃照片')]:
    payload=json.loads(records[index]['raw'])
    body=payload['response_text']; first=body.split('。')[0]+'。'
    cleaned=control_model_text(body,request)
    out[label]={'record_index':index,'first_sentence_local_issues':control_model_text(first,request).issues,
        'whole_issues':cleaned.issues,'body_changed':cleaned.text!=body,
        'media_cleanup_changes_body':display_text(cleaned.text,media_reply=True)!=cleaned.text}
    # Same completed response_text, different unseen object suffixes.
    for suffix,value in [('valid',{}),('invalid_extra',{'unexpected':True}),
                         ('unknown_source',{'evidence_refs':['knowledge_missing']})]:
        try:
            draft=CompanionDraft.model_validate({'response_text':first,**value})
            validate_provided_refs(draft,[])
            status='accepted'
        except ValueError as exc:status=type(exc).__name__
        out[label][suffix]=status
out['constructed_route_counterexample']={'provenance':'synthetic, not Suzhou recording',
    'issues':unsupported_advice('园内全程平路，步行很轻松。'),
    'retained':control_model_text('可以慢慢欣赏园林。园内全程平路，步行很轻松。','苏州慢游').text}
# Even sentence-local controls have end-of-document formatting dependencies.
prefix='可以慢慢逛，'; full=prefix+'园内全程平路。'
out['format_dependency']={'prefix_clean':control_model_text(prefix,'').text,
    'full_clean':control_model_text(full,'').text}
current=json.loads((ROOT/'artifacts/thinking-stream-20261102/simple-private.json').read_text(encoding='utf8'))['messages'][-1]
out['suzhou_evidence']={'raw_model_record_available':False,
    'persisted_body_issues':unsupported_advice(current['assistant'],current['user']),
    'aggregate_issues':current['companion_result']['claim_validation_issues'],
    'warning':'Aggregate diagnostics cannot identify the original offending surface or exact clause.'}
print(json.dumps(out,ensure_ascii=False,indent=2))
